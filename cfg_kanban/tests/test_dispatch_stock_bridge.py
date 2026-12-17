"""Quantity-only reservation bridge; no live ERP/site acceptance implied."""
import ast
import datetime as dt
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from cfg_kanban.services import permission_bridge_model as roles
from cfg_kanban.tests import test_dispatch_approvals as approval_fixture
from cfg_kanban.tests import test_dispatch_reservation_hardening as reservation_fixture

Row, PLAN, BRIDGE = approval_fixture.Row, approval_fixture.PLAN, approval_fixture.BRIDGE

ROOT = Path(__file__).resolve().parents[1]
HU = 'CFG Kanban Handling Unit'
NOW = dt.datetime(2026, 12, 11, 12)


def load(path, scope, names=None):
    body = []
    for node in ast.parse((ROOT / path).read_text()).body:
        if isinstance(node, ast.FunctionDef) and (names is None or node.name in names):
            node.decorator_list = []; body.append(node)
        elif names is None and isinstance(node, ast.Assign):
            body.append(node)
    exec(compile(ast.Module(body=body, type_ignores=[]), str(path), 'exec'), scope)
    return scope


class TestDispatchStockBridge(unittest.TestCase):
    def setUp(self):
        self.b = approval_fixture.TestDispatchApprovals(); self.b.setUp(); self.addCleanup(self.b.doCleanups)
        self.f, self.data, self.plan = self.b.f, self.b.data, self.b.plan
        self.op, self.session, self.setup = self.b.operator, self.b.session, self.b.setup
        self.op.update(active=1, can_start=1)
        self.session.expires_on = NOW + dt.timedelta(hours=1)
        self.f.session = Row(user=self.session.terminal_user)
        self.f.get_roles = lambda user=None: ['Stock Manager'] if user == 'private@example.com' else ['Kanban Terminal', 'All', 'Desk User']
        self.f.set_user = Mock(side_effect=AssertionError('Must not elevate the HTTP user'))
        self.setup.allow_dispatch_reservations = 1; self.plan.state = 'Approved'
        self.plan.lines[0].update(doctype='CFG Kanban Dispatch Plan Line', batch_no=None)
        self.line = self.plan.lines[0]
        self.unit = Row(doctype=HU, name='HU1', item_code=self.line.item_code, stock_uom=self.line.stock_uom,
            batch_no=None, inventory_company=self.plan.company, current_warehouse=self.plan.source_warehouse,
            current_qty=24, reserved_qty=0, available_qty=24, identity_state='Active', quality_state='Released')
        self.data[HU] = {self.unit.name: self.unit}
        self.data['Warehouse'] = {self.plan.source_warehouse: Row(doctype='Warehouse', name=self.plan.source_warehouse,
            company=self.plan.company, disabled=0, is_group=0)}
        self.data['Item'] = {self.line.item_code: Row(doctype='Item', name=self.line.item_code,
            stock_uom=self.line.stock_uom, is_stock_item=1, has_batch_no=0, has_serial_no=0)}
        self.data['Batch'] = {'B1': Row(doctype='Batch', name='B1', item=self.line.item_code)}
        for name in ('is_stock_item', 'has_batch_no', 'has_serial_no', 'inventory_company', 'current_warehouse',
                     'current_qty', 'available_qty', 'reserved_qty', 'quality_state', 'identity_state', 'item'):
            self.b.fields[name] = Row(fieldname=name, permlevel=0)
        for name in (PLAN, 'Company', 'CFG Kanban Dispatch Plan Line', HU, 'Item', 'Warehouse', 'Batch'):
            meta = Row(self.b.meta[PLAN]); meta.name = name; self.b.meta[name] = meta
        self.ledger_qty = 30; self.native_calls = []; self.ledger_reads = []; self.batch_reads = []
        utils = types.ModuleType('erpnext.stock.utils')
        def native_balance(item, warehouse, **kw):
            self.native_calls.append((item, warehouse))
            if not self.f.has_permission('Item', 'read', user=self.session.terminal_user):
                raise PermissionError('No permission for Item')
            return self.ledger_qty
        utils.get_stock_balance = native_balance
        ledger = types.ModuleType('erpnext.stock.stock_ledger')
        ledger.get_previous_sle = lambda args, **kw: self.read_ledger(args, kw)
        batch = types.ModuleType('erpnext.stock.doctype.batch.batch')
        batch.get_batch_qty = lambda **kw: self.read_batch(kw)
        planning = types.ModuleType('cfg_kanban.services.dispatch_planning')
        planning._assert_plan_authorized = self.b.planning._assert_plan_authorized
        planning._view_all = self.b.planning._view_all
        planning._responsibilities = self.b.planning._responsibilities
        modules = {m.__name__: m for m in (utils, ledger, batch, planning)}
        patcher = patch.dict(sys.modules, modules); patcher.start(); self.addCleanup(patcher.stop)
        import cfg_kanban.services as package
        patcher = patch.object(package, 'dispatch_planning', planning, create=True); patcher.start(); self.addCleanup(patcher.stop)
        self.ns = load('services/dispatch_stock_bridge.py', dict(frappe=self.f, roles=roles,
            cint=lambda x: int(x or 0), flt=lambda x: float(x or 0), now_datetime=lambda: NOW,
            getdate=lambda: NOW.date(), get_datetime=lambda x: x))
        self.foundation = load('services/logistics_foundation.py', dict(frappe=self.f,
            flt=lambda x: float(x or 0), today=lambda: NOW.date()), {'assert_erp_stock'})

    def enable_native(self):
        self.original_assignments=list(self.op.erp_bridge_roles)
        self.op.erp_bridge_roles=[];self.b.native=True
        self.native_denied=set();self.native_field_denied=set();self.native_levels=[0]
        self.native_field_calls=[]
        self.f.get_roles=lambda user=None:['Stock Manager','All','Desk User']
        original=self.f.has_permission
        def permission(doctype,ptype,doc=None,user=None):
            if user==self.session.terminal_user and (doctype in self.native_denied
                    or (doctype,doc.name if doc is not None else None) in self.native_denied):
                return False
            return original(doctype,ptype,doc=doc,user=user)
        self.f.has_permission=permission
        self.b.fields['lines'].fieldtype='Table'
        for meta in self.b.meta.values():
            meta.get_permlevel_access=lambda **kw:self.native_levels
        native_model=types.ModuleType('frappe.model')
        def permitted(doctype,**kwargs):
            self.native_field_calls.append((doctype,dict(kwargs)))
            return [name for name,field in self.b.fields.items()
                if field.get('fieldtype') not in ('Table','Table MultiSelect')
                and int(field.permlevel or 0) in self.native_levels
                and (doctype,name) not in self.native_field_denied]
        native_model.get_permitted_fields=permitted
        patcher=patch.dict(sys.modules,{'frappe.model':native_model});patcher.start();self.addCleanup(patcher.stop)

    def test_native_stock_reader_works_without_mirror_or_private_executor(self):
        self.enable_native();self.setup.execution_user='NOT-CONFIGURED'
        self.assertIsNone(self.reader())
        self.assertEqual(self.assert_stock(),30)
        self.assertEqual(self.native_calls,[(self.unit.item_code,self.plan.source_warehouse)])
        self.assertFalse(self.ledger_reads);self.f.set_user.assert_not_called()
    def test_native_read_checks_every_required_source_document(self):
        self.enable_native()
        for doctype in ('Company',PLAN,'Item','Warehouse',HU):
            with self.subTest(doctype=doctype):
                self.native_denied.add(doctype)
                with self.assertRaisesRegex(PermissionError,'Native ERP Read'):self.reader()
                self.native_denied.clear()
        self.assertFalse(self.native_calls)
    def test_native_value_fields_and_parent_table_levels_are_protected(self):
        self.enable_native();self.assertIsNone(self.reader())
        self.assertTrue(any(name=='CFG Kanban Dispatch Plan Line' and kw['parenttype']==PLAN
            for name,kw in self.native_field_calls))
        self.native_field_denied.add(('Item','stock_uom'))
        with self.assertRaisesRegex(PermissionError,'required Dispatch stock fields'):self.reader()
        self.native_field_denied.clear();self.b.fields['lines'].permlevel=1
        with self.assertRaisesRegex(PermissionError,'required Dispatch stock table'):self.reader()
    def test_native_company_and_document_user_restrictions_are_not_bypassed(self):
        self.enable_native();self.b.allowed_companies=[{'doc':'Company B'}]
        with self.assertRaises(PermissionError):self.reader()
        self.b.allowed_companies=[]
        self.native_denied.add(('Warehouse',self.plan.source_warehouse))
        with self.assertRaises(PermissionError):self.reader()
        self.assertFalse(self.native_calls)
    def test_native_permission_revocation_applies_to_the_next_request(self):
        self.enable_native();self.assert_stock();self.b.native=False
        with self.assertRaises(PermissionError):self.assert_stock()
        self.assertEqual(len(self.native_calls),1)
    def test_native_path_keeps_operator_identity_action_and_expiry_checks(self):
        self.enable_native()
        for row,field,value in ((self.op,'can_start',0),(self.op,'active',0),
                (self.session,'employee','OTHER'),(self.session,'active',0),
                (self.session,'expires_on',NOW-dt.timedelta(seconds=1))):
            old=row[field];row[field]=value
            with self.subTest(field=field),self.assertRaises(PermissionError):self.reader()
            row[field]=old
        self.op.responsibilities=[Row(responsibility='OTHER')]
        with self.assertRaises(PermissionError):self.reader()
    def test_native_http_fallback_is_unavailable_to_workers_mobile_or_mirror_actors(self):
        self.enable_native();self.f.local.request=None
        with self.assertRaises(PermissionError):self.reader()
        self.f.local.request=object();self.f.local.cfg_mobile_actor=object()
        with self.assertRaises(PermissionError):self.reader()
        self.f.local.cfg_mobile_actor=None
        self.f.local.session_obj=Row(user='OTHER-AUTHENTICATED-USER')
        with self.assertRaises(PermissionError):self.reader()
        self.f.local.session_obj=None
        token=roles.ACTOR.set(object())
        try:
            with self.assertRaises(PermissionError):self.reader()
        finally:roles.ACTOR.reset(token)
        from cfg_kanban.services.driver_bridge_policy import ACTOR
        token=ACTOR.set(object())
        try:
            with self.assertRaises(PermissionError):self.reader()
        finally:ACTOR.reset(token)
    def test_matching_mirror_denial_cannot_escape_through_broader_native_rights(self):
        self.enable_native();self.op.erp_bridge_roles=self.original_assignments
        self.native_levels=[0,1];self.b.fields['current_qty'].permlevel=1
        with self.assertRaisesRegex(PermissionError,'Mirrored ERP roles'):self.reader()
        self.assertFalse(self.native_calls)
    def test_native_batch_source_still_requires_item_and_batch_read(self):
        self.enable_native();self.unit.batch_no='B1';self.line.batch_no='B1'
        self.native_denied.add('Batch')
        with self.assertRaises(PermissionError):self.reader()
        self.native_denied.clear();self.assertEqual(self.assert_stock(),30)
        self.assertEqual(self.batch_reads[0]['batch_no'],'B1')
    def test_native_second_company_is_taken_from_the_plan_not_a_default_company(self):
        self.enable_native();self.plan.company=self.setup.company='Company B'
        self.unit.inventory_company='Company B';self.unit.current_warehouse=self.plan.source_warehouse='SECONDARY'
        self.data['Warehouse']['SECONDARY']=Row(doctype='Warehouse',name='SECONDARY',company='Company B',disabled=0,is_group=0)
        self.b.allowed_companies=[{'doc':'Company B'}]
        self.assertEqual(self.assert_stock(),30)
        self.assertEqual(self.native_calls,[(self.unit.item_code,'SECONDARY')])

    def read_ledger(self, args, kwargs):
        self.ledger_reads.append((dict(args), kwargs))
        return Row(qty_after_transaction=self.ledger_qty, valuation_rate=99999, stock_value=12345678)

    def read_batch(self, kwargs):
        self.batch_reads.append(kwargs); return self.ledger_qty

    def reader(self, unit=True, batch_no=None):
        return self.ns['reader'](self.setup.name, self.plan, self.line, self.unit if unit else None,
                                 self.op, self.session, batch_no=batch_no)

    def assert_stock(self, qty=24, bridged=True):
        kwargs = {'balance_reader': self.reader()} if bridged else {}
        return self.foundation['assert_erp_stock'](self.unit, self.plan.source_warehouse, qty, **kwargs)

    def test_original_native_item_denial_is_reproduced_and_bridge_checks_real_quantity(self):
        with self.assertRaisesRegex(PermissionError, 'No permission for Item'):
            self.assert_stock(bridged=False)
        self.native_calls.clear()
        self.assertEqual(self.assert_stock(), 30)
        self.assertFalse(self.native_calls)
        self.assertFalse(self.f.has_permission('Item', 'read', user=self.session.terminal_user))
        self.f.set_user.assert_not_called()

    def test_exact_item_warehouse_current_date_and_lock_are_passed_to_erp_reader(self):
        self.assert_stock()
        args, kw = self.ledger_reads[0]
        self.assertEqual(args, dict(item_code=self.line.item_code, warehouse=self.plan.source_warehouse,
                                   posting_date=NOW.date(), posting_time=NOW.time()))
        self.assertTrue(kw['for_update'])

    def test_insufficient_erp_balance_still_blocks_reservation(self):
        self.ledger_qty = 1
        with self.assertRaisesRegex(ValueError, 'below requested quantity'): self.assert_stock()

    def test_missing_ledger_row_is_zero_not_an_approval(self):
        ledger = sys.modules['erpnext.stock.stock_ledger']
        with patch.object(ledger, 'get_previous_sle', return_value={}):
            with self.assertRaisesRegex(ValueError, 'below requested quantity'): self.assert_stock()

    def test_bound_reader_cannot_be_used_for_another_item_warehouse_or_batch(self):
        reader = self.reader()
        for field, value in [('item_code', 'OTHER'), ('batch_no', 'B2'), ('inventory_company', 'Company B')]:
            changed = Row(self.unit); changed[field] = value
            with self.assertRaises(PermissionError): reader(changed, self.plan.source_warehouse)
        with self.assertRaises(PermissionError): reader(self.unit, 'OTHER')
        self.assertFalse(self.ledger_reads)

    def test_batch_stock_uses_exact_erp_batch_reader_and_requires_batch_read(self):
        self.unit.batch_no = 'B1'
        self.assertEqual(self.assert_stock(), 30)
        self.assertEqual(self.batch_reads[0], dict(batch_no='B1', warehouse=self.plan.source_warehouse,
            item_code=self.line.item_code, posting_date=NOW.date(), for_stock_levels=True))
        self.b.meta['Batch'].permissions = []
        with self.assertRaises(PermissionError): self.reader()

    def test_nonstock_item_preserves_operational_inventory_behavior(self):
        self.data['Item'][self.line.item_code].is_stock_item = 0
        self.assertIsNone(self.assert_stock()); self.assertFalse(self.ledger_reads)

    def test_no_valuation_or_generic_read_api_is_exposed(self):
        result = self.assert_stock()
        self.assertIsInstance(result, float)
        source = (ROOT / 'services/dispatch_stock_bridge.py').read_text()
        self.assertNotIn('@frappe.whitelist', source)
        self.assertNotIn('frappe.set_user(', source)
        self.assertNotIn('ignore_permissions=True', source)

    def test_expired_removed_disabled_and_wrong_scope_mirrors_are_denied(self):
        row = self.op.erp_bridge_roles[0]
        for values in ({'effective_until': '2026-12-10'}, {'company': 'Company B'},
                       {'responsibility': 'Other'}, {'operation': 'Rinsing'}, {'workstation': 'Station'}):
            saved = dict(row); row.update(values)
            with self.assertRaises(PermissionError): self.reader()
            row.clear(); row.update(saved)
        self.data['Role']['Dispatch Supervisor'].disabled = 1
        with self.assertRaises(PermissionError): self.reader()

    def test_permission_revocation_applies_on_next_request(self):
        self.assert_stock(); self.op.erp_bridge_roles = []
        with self.assertRaises(PermissionError): self.assert_stock()

    def test_mirrored_item_warehouse_plan_and_tag_read_are_all_required(self):
        for doctype in ('Item', 'Warehouse', PLAN, HU, 'Company'):
            saved = self.b.meta[doctype].permissions; self.b.meta[doctype].permissions = []
            with self.subTest(doctype=doctype), self.assertRaises(PermissionError): self.reader()
            self.b.meta[doctype].permissions = saved

    def test_field_level_read_restrictions_apply(self):
        self.b.fields['current_qty'].permlevel = 1
        with self.assertRaises(PermissionError): self.reader()

    def test_executor_native_read_and_enabled_state_are_required(self):
        for doctype in ('Item', 'Warehouse', PLAN, HU, 'Company'):
            self.b.executor_denied.add(doctype)
            with self.subTest(doctype=doctype), self.assertRaises(PermissionError): self.reader()
            self.b.executor_denied.clear()
        self.data['User']['private@example.com'].enabled = 0
        with self.assertRaises(PermissionError): self.reader()

    def test_company_scope_and_tag_source_mismatch_are_denied(self):
        self.b.allowed_companies = [{'doc': 'Company B'}]
        with self.assertRaises(PermissionError): self.reader()
        self.b.allowed_companies = []; self.unit.current_warehouse = 'Elsewhere'
        with self.assertRaises(PermissionError): self.reader()

    def test_untagged_reservations_receive_same_role_gates(self):
        self.assertIsNone(self.reader(unit=False))
        self.line.batch_no = 'B1'
        with self.assertRaises(PermissionError): self.reader(unit=False, batch_no='OTHER')
        self.line.batch_no = None
        self.op.erp_bridge_roles = []
        with self.assertRaises(PermissionError): self.reader(unit=False)

    def test_stock_operator_with_start_and_responsibility_can_reserve_without_override(self):
        self.op.update(kanban_role='Operator', can_override=0)
        self.assertEqual(self.assert_stock(), 30)

    def test_wrong_dispatch_responsibility_and_foreign_bridge_company_are_denied(self):
        self.op.responsibilities = [Row(responsibility='Other')]
        with self.assertRaises(PermissionError): self.reader()
        self.op.responsibilities = [Row(responsibility='Logistics Dispatch')]
        self.setup.company = 'Company B'
        with self.assertRaises(PermissionError): self.reader()

    def test_executor_child_field_restriction_is_not_bypassed_by_mirror_grant(self):
        self.b.fields['requested_qty'].permlevel = 1
        self.b.meta[PLAN].permissions = list(self.b.meta[PLAN].permissions) + [
            Row(role='Dispatch Supervisor', permlevel=1, read=1)]
        with self.assertRaisesRegex(PermissionError, 'private execution user'): self.reader()

    def test_bridge_disabled_inactive_or_changed_operator_and_start_denials(self):
        for target, key, value in ((self.setup, 'allow_dispatch_reservations', 0),
            (self.op, 'can_start', 0), (self.op, 'active', 0), (self.session, 'active', 0),
            (self.session, 'employee', 'OTHER'), (self.session, 'terminal_user', 'OTHER'),
            (self.session, 'development_proxy', 1), (self.session, 'expires_on', NOW)):
            saved = target[key]; target[key] = value
            with self.subTest(key=key), self.assertRaises(PermissionError): self.reader()
            target[key] = saved


class TestReservationEntryPoints(unittest.TestCase):
    def setUp(self):
        self.a = reservation_fixture.TestDispatchReservationHardening(); self.a.setUp(); self.addCleanup(self.a.doCleanups)
        load('services/dispatch_planning.py', self.a.native,
             {'reserve_dispatch_tag', 'reserve_dispatch_untagged', '_reservation_stock_reader'})
        self.native_balance = Mock(side_effect=PermissionError('No permission for Item'))
        native = types.ModuleType('erpnext.stock.utils'); native.get_stock_balance = self.native_balance
        patcher = patch.dict(sys.modules, {native.__name__: native}); patcher.start(); self.addCleanup(patcher.stop)
        self.a.native['assert_erp_stock'] = load('services/logistics_foundation.py', dict(frappe=self.a.b.frappe,
            today=lambda: NOW.date(), flt=lambda x: float(x or 0)), {'assert_erp_stock'})['assert_erp_stock']
        self.a.b.add(BRIDGE, 'BRIDGE', company=self.a.plan.company, enabled=1, allow_dispatch_reservations=1)
        self.balance = 4; self.calls = []
        bridge = types.ModuleType('cfg_kanban.services.dispatch_stock_bridge')
        def factory(setup, plan, line, unit, operator, session, **kw):
            self.calls.append((setup, plan.name, line.name, unit.name if unit else None, operator.employee))
            return (lambda unit, warehouse: self.balance) if unit else None
        bridge.reader = factory
        patcher = patch.dict(sys.modules, {bridge.__name__: bridge}); patcher.start(); self.addCleanup(patcher.stop)

    def test_reported_tag_scan_reserves_once_with_no_native_item_permission(self):
        self.a.reserve_tag(); self.a.reserve_tag()
        self.assertEqual(len(self.a.ledger), 1); self.assertEqual(len(self.a.data["CFG Kanban Dispatch Allocation"]), 1)
        self.native_balance.assert_not_called()
        self.assertEqual(self.calls[0][1:4], (self.a.plan.name, self.a.line.name, self.a.unit.name))

    def test_real_foundation_still_blocks_short_stock_before_any_allocation(self):
        self.balance = 0
        with self.assertRaisesRegex(ValueError, 'below requested quantity'): self.a.reserve_tag()
        self.assertFalse(self.a.ledger); self.assertFalse(self.a.data.get('CFG Kanban Dispatch Allocation'))

    def test_disabled_bridge_keeps_original_native_item_denial(self):
        self.a.data[BRIDGE]['BRIDGE'].allow_dispatch_reservations = 0
        with self.assertRaisesRegex(PermissionError, 'No permission for Item'): self.a.reserve_tag()
        self.assertFalse(self.a.ledger)

    def test_untagged_reservation_enters_same_context_gate(self):
        self.a.reserve_loose()
        self.assertIsNone(self.calls[0][3])

    def test_revoked_adapter_permission_denies_receipt_replay_before_any_second_write(self):
        self.a.reserve_tag()
        bridge = sys.modules['cfg_kanban.services.dispatch_stock_bridge']
        with patch.object(bridge, 'reader', side_effect=PermissionError('Mirror revoked')):
            with self.assertRaisesRegex(PermissionError, 'Mirror revoked'): self.a.reserve_tag()
        self.assertEqual(len(self.a.ledger), 1)


if __name__ == '__main__':
    unittest.main()
