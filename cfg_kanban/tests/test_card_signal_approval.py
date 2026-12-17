"""Offline Card policy/runtime regressions with the native-permission fixture.

The real resolver, validation and activation functions run against document/DB
substitutes. ERP controllers, process-task gates and release handlers require
live-site acceptance; these tests do not claim ERP integration coverage.
"""
import ast
import copy
import json
from pathlib import Path
import types
import unittest
from unittest.mock import patch

from cfg_kanban.tests import test_replenishment_permissions as base

ROOT = Path(__file__).resolve().parents[1]


class CardPolicyTests(unittest.TestCase):
    def setUp(self):
        self.env = base.Env()
        self.addCleanup(self.env.close)
        self.roles = ['Manufacturing User']
        self.env.frappe.get_roles = lambda: self.roles
        self.master = self.env.master
        self.master.update(automation_policy_source='Master Override', automation_level='Approval',
            stock_uom='Nos', replenishment_qty=5, source_warehouse='SOURCE',
            default_priority='Normal', wip_warehouse='WIP', bom='BOM')
        self.card = self.env.card
        self.card.update(card_type='Physical Batch Card', kanban_master=self.master.name,
            active=1, blocked=0, active_cycle=None, kanban_qty=5, modified='2026-12-17 10:00:00',
            signal_approval_policy=None, current_state='Available')
        self.card.is_new = lambda: False
        self.before = base.Doc(self.env, dict(self.card))
        self.card.get_doc_before_save = lambda: self.before
        self.automation = base.load('services/automation_policy.py', {'frappe': self.env.frappe})
        self.policy = base.load('services/card_signal_approval.py', {
            'frappe': self.env.frappe, 'json': json,
            'get_automation_policy_snapshot': self.automation.get_automation_policy_snapshot,
            'AUTOMATION_LEVELS': self.automation.AUTOMATION_LEVELS})
        self.env.trigger.get_card_automation_policy_snapshot = self.policy.get_card_automation_policy_snapshot
        self.env.trigger.ensure_tasks = lambda *args: None
        self.gate = True
        self.env.trigger.evaluate_gate = lambda *args: {'open': self.gate}
        self.released = []
        self.env.trigger.execute_command = lambda name: self.released.append(('command', name))
        self.env.trigger.create_material_request_command = lambda name: types.SimpleNamespace(name='MR-COMMAND')
        self.env.trigger.continue_purchase_execution = lambda name: {'status': 'Purchase Order Draft'}
        self.old_get_value = self.env.db.get_value
        self.env.db.get_value = self.get_value

    def get_value(self, doctype, name, field, **kwargs):
        if isinstance(field, (list, tuple)):
            values = {f: self.old_get_value(doctype, name, f) for f in field}
            if not any(v is not None for v in values.values()):
                return None
            return types.SimpleNamespace(**values)
        return self.old_get_value(doctype, name, field, **kwargs)

    def resolve(self, cycle=None):
        return self.policy.get_card_automation_policy_snapshot(self.master, self.card, cycle)

    def activate(self, control='Production'):
        self.master.control_type = control
        with patch.dict('sys.modules', {name: types.SimpleNamespace(**{function:
                lambda signal, kind=kind: self.released.append((kind, signal))})
                for name, function, kind in [
                    ('cfg_kanban.services.internal_transfer', 'create_transfer_manifest', 'Transfer'),
                    ('cfg_kanban.services.withdrawal', 'release_withdrawal', 'Withdrawal'),
                    ('cfg_kanban.services.certificate_process', 'release_certificate_process', 'Certificate Process')]}):
            result = self.env.trigger.consume_card(self.card.name, event_token='SCAN-ONE')
        return result, self.env.get_doc('CFG Kanban Signal', result['signal'])

    def test_blank_card_preserves_master_and_global_sources(self):
        for source, master_level, global_level, expected in [
                ('Master Override', 'Approval', 'Automatic', 'Approval'),
                ('Master Override', 'Automatic', 'Approval', 'Automatic'),
                ('Use Global Default', 'Automatic', 'Approval', 'Approval'),
                ('Use Global Default', 'Approval', 'Automatic', 'Automatic'),
                ('Master Override', 'Signal Only', 'Automatic', 'Signal Only')]:
            with self.subTest(source=source, level=expected):
                self.master.update(automation_policy_source=source, automation_level=master_level)
                self.env.settings['default_automation_level'] = global_level
                result = self.resolve()
                self.assertEqual(result['effective_level'], expected)
                self.assertEqual(result['source'], source)
                self.assertEqual(result['card_policy'], self.policy.INHERIT)

    def test_card_overrides_approval_and_automatic_in_both_directions(self):
        for source in ('Master Override', 'Use Global Default'):
            self.master.automation_policy_source = source
            for value, configured, expected in [
                    (self.policy.AUTOMATIC, 'Approval', 'Automatic'),
                    (self.policy.AUTOMATIC, 'Signal Only', 'Automatic'),
                    (self.policy.REQUIRE, 'Automatic', 'Approval')]:
                self.card.signal_approval_policy = value
                self.master.automation_level = configured
                self.env.settings['default_automation_level'] = configured
                result = self.resolve()
                self.assertEqual(result['effective_level'], expected)
                self.assertEqual(result['master_effective_level'], configured)
                self.assertEqual(result['source'], 'Card Override')

    def test_invalid_stored_override_fails_closed_and_save_rejects_it(self):
        self.master.automation_level = 'Automatic'
        self.card.signal_approval_policy = 'garbled'
        self.assertEqual(self.resolve()['effective_level'], 'Approval')
        with self.assertRaisesRegex(ValueError, 'valid Initial'):
            self.policy.validate_card_policy(self.card)

    def test_nonphysical_cards_cannot_save_override_and_do_not_use_it(self):
        for kind in ('Process Kanban', 'Station Kanban', 'Task Card', 'Location Card', 'DocType Action Card'):
            self.card.card_type = kind
            self.card.signal_approval_policy = self.policy.AUTOMATIC
            self.assertEqual(self.resolve()['effective_level'], 'Approval')
            with self.assertRaisesRegex(ValueError, 'only to physical'):
                self.policy.validate_card_policy(self.card)

    def test_wrong_master_is_rejected(self):
        self.card.kanban_master = 'OTHER'
        with self.assertRaisesRegex(ValueError, 'do not match'):
            self.resolve()

    def test_default_save_needs_no_new_role(self):
        self.policy.validate_card_policy(self.card)
        self.assertEqual(self.card.signal_approval_policy, self.policy.INHERIT)

    def test_worker_cannot_change_policy_through_direct_save(self):
        for selected in (self.policy.AUTOMATIC, self.policy.REQUIRE):
            self.card.signal_approval_policy = selected
            with self.assertRaisesRegex(PermissionError, 'setup manager'):
                self.policy.validate_card_policy(self.card)

    def test_setup_roles_and_builtin_admin_can_configure_policy(self):
        self.card.signal_approval_policy = self.policy.AUTOMATIC
        for role in self.policy.CONFIGURATION_ROLES:
            self.roles[:] = [role]
            self.policy.validate_card_policy(self.card)
        self.roles[:] = []
        self.env.frappe.session.user = 'Administrator'
        self.policy.validate_card_policy(self.card)

    def test_duplicate_new_card_with_override_requires_manager(self):
        self.card.is_new = lambda: True
        self.card.signal_approval_policy = self.policy.AUTOMATIC
        with self.assertRaises(PermissionError):
            self.policy.validate_card_policy(self.card)

    def test_live_cycle_blocks_manager_policy_change_but_not_unrelated_save(self):
        self.roles[:] = ['System Manager']
        self.before.active_cycle = 'LIVE-CYCLE'
        self.card.signal_approval_policy = self.policy.AUTOMATIC
        with self.assertRaisesRegex(ValueError, 'active Cycle'):
            self.policy.validate_card_policy(self.card)
        self.before.signal_approval_policy = self.policy.AUTOMATIC
        self.roles[:] = []
        self.policy.validate_card_policy(self.card)

    def test_card_automatic_dispatches_all_supported_physical_signal_types(self):
        for control in ('Production', 'Purchase Replenishment', 'Transfer', 'Withdrawal', 'Certificate Process'):
            with self.subTest(control=control):
                self.card.active_cycle = None
                # Give each physical activation its own physical Card identity.
                self.card.name = 'CARD-' + control
                self.env.data['CFG Kanban Card'][self.card.name] = self.card
                self.card.signal_approval_policy = self.policy.AUTOMATIC
                result, signal = self.activate(control)
                self.assertIn(signal.status, ('Validated', 'Executing'))
                snapshot = json.loads(signal.activation_policy_snapshot)
                self.assertEqual(snapshot['effective_level'], 'Automatic')
                self.assertEqual(snapshot['master_effective_level'], 'Approval')
                self.assertEqual(snapshot['card'], self.card.name)
                self.assertEqual(self.card.active_cycle, result['cycle'])
        self.assertEqual(len(self.released), 5)

    def test_physical_unit_card_uses_same_policy_and_activation_path(self):
        self.card.card_type = 'Physical Unit Card'
        self.card.signal_approval_policy = self.policy.AUTOMATIC
        _, signal = self.activate()
        self.assertEqual(signal.automation_level, 'Automatic')
        self.assertEqual(len(self.released), 1)

    def test_missing_global_policy_defaults_to_approval(self):
        self.master.automation_policy_source = 'Use Global Default'
        self.master.automation_level = 'Automatic'
        self.env.settings['default_automation_level'] = None
        self.assertEqual(self.resolve()['effective_level'], 'Approval')

    def test_card_required_overrides_automatic_and_leaves_no_erp_command(self):
        self.master.automation_level = 'Automatic'
        self.card.signal_approval_policy = self.policy.REQUIRE
        _, signal = self.activate()
        self.assertEqual(signal.status, 'Waiting Approval')
        self.assertEqual(signal.automation_level, 'Approval')
        self.assertEqual(self.released, [])
        self.assertNotIn('CFG ERP Command', self.env.data)

    def test_mandatory_start_gate_is_never_bypassed(self):
        self.gate = False
        self.card.signal_approval_policy = self.policy.AUTOMATIC
        _, signal = self.activate()
        self.assertEqual(signal.status, 'Waiting Approval')
        self.assertEqual(signal.automation_level, 'Automatic')
        self.assertEqual(self.released, [])

    def test_inactive_or_blocked_cards_still_refuse_activation(self):
        self.card.signal_approval_policy = self.policy.AUTOMATIC
        for active, blocked in ((0, 0), (1, 1)):
            self.card.update(active=active, blocked=blocked)
            with self.assertRaisesRegex(ValueError, 'inactive or blocked'):
                self.activate()
        self.assertFalse(self.released)

    def test_retry_keeps_same_cycle_signal_and_single_release(self):
        self.card.signal_approval_policy = self.policy.AUTOMATIC
        result, signal = self.activate()
        again, retry_signal = self.activate()
        self.assertTrue(again['duplicate'])
        self.assertEqual(again['cycle'], result['cycle'])
        self.assertEqual(retry_signal.name, signal.name)
        self.assertEqual(len(self.released), 1)

    def test_native_erp_denial_still_rolls_back_automatic_activation(self):
        self.card.signal_approval_policy = self.policy.AUTOMATIC
        for control, denied in [('Production', ('Work Order', 'create')),
                ('Purchase Replenishment', ('Purchase Order', 'create'))]:
            self.env.denied = {denied}
            self.env.db.savepoint('request')
            before = copy.deepcopy(self.env.data)
            with self.assertRaises(PermissionError):
                try:
                    self.activate(control)
                except PermissionError:
                    # HTTP failed POST rolls back its transaction in Frappe.
                    self.env.db.rollback(save_point='request')
                    raise
            self.assertEqual(self.env.data, before)
            self.assertEqual(self.released, [])

    def test_active_context_uses_recorded_policy_after_settings_change(self):
        self.card.signal_approval_policy = self.policy.REQUIRE
        result, signal = self.activate()
        self.master.automation_level = 'Automatic'
        self.card.signal_approval_policy = self.policy.AUTOMATIC  # even tampered values cannot rewrite history
        cycle = self.env.get_doc('CFG Kanban Cycle', result['cycle'])
        self.assertEqual(self.resolve(cycle), json.loads(signal.activation_policy_snapshot))

    def test_legacy_and_invalid_signal_snapshot_keep_stored_level(self):
        self.master.automation_level = 'Automatic'
        signal = self.env.signal
        signal.automation_level = 'Approval'
        for snapshot in (None, '', 'invalid json', '[]', '{"card":"OTHER"}'):
            signal.activation_policy_snapshot = snapshot
            result = self.resolve(self.env.cycle)
            self.assertEqual(result['effective_level'], 'Approval')
            self.assertEqual(result['source'], 'Saved Signal')

    def test_worker_cannot_remove_existing_required_override(self):
        self.before.signal_approval_policy = self.policy.REQUIRE
        self.card.signal_approval_policy = None
        with self.assertRaises(PermissionError):
            self.policy.validate_card_policy(self.card)

    def test_controlled_card_replacement_retains_original_signal_snapshot(self):
        self.card.signal_approval_policy = self.policy.REQUIRE
        result, signal = self.activate()
        cycle = self.env.get_doc('CFG Kanban Cycle', result['cycle'])
        self.card.name = 'REPLACEMENT-CARD'
        cycle.kanban_card = self.card.name
        self.master.automation_level = 'Automatic'
        self.assertEqual(self.resolve(cycle), json.loads(signal.activation_policy_snapshot))
        self.assertEqual(self.resolve(cycle)['card'], 'CARD')

    def test_signal_snapshot_normal_save_is_immutable_but_status_can_change(self):
        path = ROOT / 'cfg_kanban/doctype/cfg_kanban_signal/cfg_kanban_signal.py'
        tree = ast.parse(path.read_text())
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef))
        namespace = {'frappe': self.env.frappe, 'Document': dict}
        exec(compile(ast.Module(body=[cls], type_ignores=[]), str(path), 'exec'), namespace)
        cls = namespace['CFGKanbanSignal']
        original = dict(activation_policy_snapshot='{"card":"CARD"}', automation_level='Approval',
            kanban_card='CARD', kanban_master='MASTER', kanban_cycle='CYCLE', status='Waiting Approval')
        current = cls(original)
        current.is_new = lambda: False
        current.get_doc_before_save = lambda: original
        current['status'] = 'Validated'
        current.validate()
        for field in ('activation_policy_snapshot', 'automation_level', 'kanban_card', 'kanban_master', 'kanban_cycle'):
            current[field] = 'changed'
            with self.assertRaisesRegex(ValueError, 'immutable'):
                current.validate()
            current[field] = original[field]

    def test_metadata_is_opt_in_and_uses_existing_card_permissions(self):
        card = json.loads((ROOT / 'cfg_kanban/doctype/cfg_kanban_card/cfg_kanban_card.json').read_text())
        fields = {f['fieldname']: f for f in card['fields']}
        self.assertEqual(fields['signal_approval_policy']['default'], self.policy.INHERIT)
        self.assertEqual(fields['signal_approval_policy']['options'].splitlines(), list(self.policy.POLICIES))
        self.assertFalse(fields['signal_approval_policy'].get('permlevel'))
        self.assertTrue(card['track_changes'])
        signal = json.loads((ROOT / 'cfg_kanban/doctype/cfg_kanban_signal/cfg_kanban_signal.json').read_text())
        self.assertTrue(next(f for f in signal['fields'] if f['fieldname'] == 'activation_policy_snapshot')['read_only'])

    def test_unrelated_trigger_and_approval_workflows_keep_existing_guards(self):
        threshold = (ROOT / 'services/inventory_threshold.py').read_text()
        self.assertNotIn('get_card_automation_policy_snapshot', threshold)
        self.assertIn('get_effective_automation_level(master)', threshold)
        approve = (ROOT / 'api/operator.py').read_text().split('def approve_signal(', 1)[1].split('\n@frappe.whitelist()', 1)[0]
        self.assertIn('assert_gate_open(', approve)
        self.assertIn('assert_release_permissions(', approve)
        self.assertIn('frappe.only_for(', approve)
