"""Real preview/start/claim services; native ERP and kiosk acceptance are separate."""
import copy
import json
import unittest
from unittest.mock import Mock, patch

from cfg_kanban.tests import test_certificate_inputs as base
from cfg_kanban.tests import test_certificate_output_pool as pool_tests


class ReceivingTagTests(unittest.TestCase):
    def setUp(self):
        # Compose the existing transaction fixture without rerunning/inheriting
        # every pool test in this new test class.
        self.h = h = pool_tests.PendingPoolTests(methodName='runTest')
        h.setUp()
        self.addCleanup(h.doCleanups)
        order = h.data['Work Order'].pop('WO')
        order.update(name='MFG-WO-07218', company='CO', production_item='ITEM')
        h.data['Work Order'][order.name] = order
        for dt in ('Job Card', 'CFG Kanban Operation Material Run'):
            for row in h.data[dt].values():
                row.work_order = order.name
        declaration = h.data[base.DECL].pop('DECL')
        declaration.update(name='OUT-2026-00012', work_order=order.name, tag_code='MESH_CONTAINER_3',
            active_tag_key=base.key('declaration', 'MESH_CONTAINER_3'))
        h.data[base.DECL][declaration.name] = declaration
        h.add('Work Order', 'MFG-WO-07217', docstatus=1, company='CO', production_item='ITEM')
        h.add('Stock Entry', 'BASE-MAN', docstatus=1, purpose='Manufacture', work_order='MFG-WO-07217', items=[])
        h.stock('103-26', 60, tag_kind='Main Stock Tag',
            origin_reference_doctype='Stock Entry', origin_reference_name='BASE-MAN', expiry_date='2027-06-30')
        h.data[base.HU]['103-26'].process_certificate_set = 'RESULT'
        h.run.db_set('output_destination_json', json.dumps(dict(version=1, required=True)))
        self.rows = [dict(scan_value='MESH_CONTAINER_3', qty=5)]

    def run_doc(self):
        return self.h.frappe.get_doc(base.RUN, 'RUN')

    def preview(self, code='103-26', rows=None):
        return self.h.destination.preview_certificate_destination('CERT-CYCLE', code,
            sources=self.rows if rows is None else rows, operator_session_token='TOKEN')

    def acknowledgement(self, value, choice=None):
        return dict(tag_code=value['tag_code'], fingerprint=value['fingerprint'],
            choice=choice or ('normal' if value['status'] == 'normal' else 'standalone'))

    def start(self, acknowledgement):
        h = self.h
        return h.process.start_certificate_process('CERT-CYCLE', 'MESH_CONTAINER_3', 5, 'START', 'TOKEN',
            sources=self.rows, output_destination=acknowledgement)

    def report(self, tag='103-26', acknowledgement=None, token='PROGRESS'):
        return self.h.process.report_certificate_process_progress('CERT-CYCLE', 5,
            output_tag_scan=tag, printed_expiry='2027-06-30', event_token=token,
            operator_session_token='TOKEN', destination_acknowledgement=acknowledgement)

    def test_first_pending_topup_warns_with_both_actual_orders_even_with_blank_cycle_wo(self):
        before = copy.deepcopy((self.h.data, self.h.ledger, self.h.events))
        value = self.preview()
        self.assertEqual(value['status'], 'work_order_mismatch')
        self.assertTrue(value['can_standalone'])
        for text in ('103-26', '60 Nos', 'MFG-WO-07217', 'MFG-WO-07218'):
            self.assertIn(text, value['warning'])
        self.assertIsNone(self.h.data['CFG Kanban Cycle']['CERT-CYCLE'].get('work_order'))
        self.assertEqual((self.h.data, self.h.ledger, self.h.events), before)
        self.assertFalse(self.h.data[base.INPUT])
        self.assertFalse(self.h.data[base.OUTPUT])

    def test_start_requires_a_review_and_explicit_standalone_choice_before_any_claim(self):
        for value in (None, self.acknowledgement(self.preview(), 'normal')):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.start(value)
            self.assertFalse(self.h.data[base.INPUT])
            self.assertFalse(self.h.data[base.OUTPUT])
            self.assertFalse(self.h.ledger)
        self.assertEqual(self.run_doc().status, 'Ready')

    def test_separate_tag_starts_with_original_sources_and_leaves_original_unclaimed(self):
        self.preview()
        value = self.preview('SEPARATE-UNUSED')
        self.start(self.acknowledgement(value))
        inputs = list(self.h.data[base.INPUT].values())
        self.assertEqual([(row.source_declaration, row.qty) for row in inputs], [('OUT-2026-00012', 5)])
        self.assertFalse(self.h.data[base.OUTPUT])
        self.assertEqual(self.run_doc().status, 'In Progress')
        self.assertEqual(json.loads(self.run_doc().output_destination_json)['tag_code'], 'SEPARATE-UNUSED')
        self.report('SEPARATE-UNUSED')
        self.assertEqual([row.tag_code for row in self.h.data[base.OUTPUT].values()], ['SEPARATE-UNUSED'])
        self.assertEqual(self.h.data[base.HU]['103-26'].current_qty, 60)

    def test_standalone_ack_is_retained_and_progress_claim_retries_exactly_once(self):
        ack = self.acknowledgement(self.preview())
        self.start(ack)
        self.start(ack)
        self.assertEqual(self.h.destination.review(self.run_doc(), '103-26')['acknowledged_choice'], 'standalone')
        self.report()
        after_claim = self.h.destination.review(self.run_doc(), '103-26')
        self.assertEqual(after_claim['acknowledged_choice'], 'standalone')
        self.assertEqual(after_claim['fingerprint'], ack['fingerprint'])
        before = copy.deepcopy((self.h.data[base.OUTPUT], self.h.data[base.PROGRESS]))
        self.report()
        self.assertEqual((self.h.data[base.OUTPUT], self.h.data[base.PROGRESS]), before)
        group = next(iter(self.h.data[base.OUTPUT].values()))
        evidence = json.loads(group.destination_acknowledgement_json)
        self.assertEqual(evidence['choice'], 'standalone')
        self.assertEqual(evidence['incoming_work_orders'], ['MFG-WO-07218'])
        self.assertEqual(self.h.data[base.HU]['103-26'].current_qty, 60)
        self.assertFalse([row for row in self.h.data['Stock Entry'].values() if row.purpose == 'Repack'])

    def test_later_cycle_cannot_join_the_incompatible_standalone_claim(self):
        self.start(self.acknowledgement(self.preview()))
        self.report()
        self.h.process.close_consolidated_certificate_process('CERT-CYCLE', operator_session_token='TOKEN')
        second = self.h.next_run(source='MESH_CONTAINER_3')
        later = self.h.destination.review(second, '103-26')
        self.assertFalse(later['can_standalone'])
        with self.assertRaises(ValueError):
            self.h.subject.output_identity(second, '103-26', 'RESULT', None, '2027-06-30',
                destination_acknowledgement=self.acknowledgement(later))
        self.assertEqual(len(self.h.data[base.OUTPUT]), 1)
        self.assertFalse(self.h.data['CFG Certificate Output Pool'])

    def test_same_work_order_normal_path_and_new_tag_need_no_warning(self):
        self.h.data['Stock Entry']['BASE-MAN'].work_order = 'MFG-WO-07218'
        for code in ('103-26', 'UNUSED'):
            with self.subTest(code=code):
                value = self.preview(code)
                self.assertEqual(value['status'], 'normal')
                self.assertEqual(value['warning'], '')
        self.start(self.acknowledgement(self.preview()))
        self.report()
        self.assertEqual(next(iter(self.h.data[base.OUTPUT].values())).output_tag_mode, 'Merge Existing')

    def test_unknown_and_mixed_destination_genealogy_requires_separate_tag(self):
        unit = self.h.data[base.HU]['103-26']
        original = copy.deepcopy(unit)
        unit.origin_reference_doctype = unit.origin_reference_name = None
        for state in ('unknown', 'mixed'):
            if state == 'mixed':
                unit.update(original)
                self.h.add(base.DECL, 'OTHER-ORIGIN', status='Posted', work_order='MFG-WO-07218', handling_unit=unit.name, qty=1)
            with self.subTest(state=state):
                value = self.preview()
                self.assertEqual(value['status'], 'unverified')
                self.assertFalse(value['can_standalone'])
                with self.assertRaisesRegex(ValueError, 'cannot be verified'):
                    self.start(self.acknowledgement(value))
                self.assertFalse(self.h.data[base.INPUT])

    def test_source_work_order_hint_alone_is_not_proof(self):
        self.h.data[base.HU]['STOCK'].work_order = 'MFG-WO-07218'
        value = self.preview(rows=[dict(scan_value='STOCK', qty=5)])
        self.assertEqual(value['status'], 'unverified')
        self.assertFalse(value['can_standalone'])

    def test_unverified_genealogy_is_inline_without_leaving_a_caught_modal_message(self):
        log = self.h.frappe.local.message_log = ['previous unrelated message']
        def inconsistent(*args, **kwargs):
            log.append('Tag Work Order differs from its genealogy')
            raise ValueError('Genealogy is inconsistent')
        with patch.object(self.h.pool, '_source_orders', side_effect=inconsistent):
            value = self.preview()
        self.assertEqual(value['status'], 'unverified')
        self.assertEqual(log, ['previous unrelated message'])

    def test_changed_source_quantity_invalidates_start_ack_before_reservation(self):
        ack = self.acknowledgement(self.preview())
        self.rows[0]['qty'] = 6
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.start(ack)
        self.assertFalse(self.h.data[base.INPUT])
        self.assertFalse(self.h.ledger)

    def test_changed_destination_and_changed_genealogy_cannot_reuse_start_ack(self):
        ack = self.acknowledgement(self.preview())
        self.start(ack)
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.report('UNUSED', ack)
        self.assertFalse(self.h.data[base.OUTPUT])
        # A retained posted contribution changes the history even if the same
        # original WO remains. It is included in the receiving fingerprint.
        self.h.add(base.DECL, 'LATER-GENEALOGY', status='Posted', work_order='MFG-WO-07217', handling_unit='103-26', qty=1)
        fresh = self.h.destination.review(self.run_doc(), '103-26')
        self.assertNotEqual(fresh['fingerprint'], ack['fingerprint'])
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.report()
        self.assertFalse(self.h.data[base.OUTPUT])
        self.report(acknowledgement=self.acknowledgement(fresh))
        self.assertEqual(len(self.h.data[base.OUTPUT]), 1)

    def test_unknown_source_or_foreign_work_order_does_not_expose_foreign_ids(self):
        self.h.data['Work Order']['MFG-WO-07217'].company = 'FOREIGN'
        value = self.preview()
        self.assertEqual(value['status'], 'unverified')
        self.assertEqual(value['existing_work_orders'], [])
        self.assertNotIn('MFG-WO-07217', value['warning'])

    def test_company_and_operator_checks_happen_before_genealogy(self):
        self.h.data[base.HU]['103-26'].inventory_company = 'FOREIGN'
        with patch.object(self.h.pool, '_source_orders') as reader:
            with self.assertRaisesRegex(ValueError, 'Company'):
                self.preview()
            reader.assert_not_called()
        with patch.object(self.h.process, '_require_run_operator', side_effect=ValueError('Scan operator QR')):
            with self.assertRaisesRegex(ValueError, 'operator'):
                self.preview()

    def test_missing_metadata_fails_before_preview_or_claim(self):
        with patch.object(self.h.frappe, 'get_meta', return_value=base.Row(has_field=lambda field:False)):
            with self.assertRaisesRegex(ValueError, 'Migrate CFG Kanban'):
                self.preview()
        self.assertFalse(self.h.data[base.INPUT])
        self.assertFalse(self.h.data[base.OUTPUT])

    def test_block_merge_and_ineligible_certificate_do_not_offer_standalone(self):
        self.h.data['CFG Process Certificate Type']['CERT'].merge_policy = 'Block Merge'
        with self.assertRaisesRegex(ValueError, 'policy blocks'):
            self.preview()
        self.h.data['CFG Process Certificate Type']['CERT'].merge_policy = 'Allow Merge'
        from cfg_kanban.services import logistics_stock_identity
        with patch.object(logistics_stock_identity, 'certificate_requirement_covered', return_value=False):
            with self.assertRaisesRegex(ValueError, 'certificate evidence'):
                self.preview()
        self.assertFalse(self.h.data[base.INPUT])
        self.assertFalse(self.h.data[base.OUTPUT])

    def test_result_set_lookup_is_explicitly_read_only(self):
        self.preview()
        self.h.process._result_certificate_set.assert_called_with(self.h.master, None, create=False)

    def test_real_result_set_lookup_does_not_insert_a_missing_set_in_read_only_mode(self):
        import ast
        import hashlib
        tree = ast.parse((base.ROOT / 'services/certificate_process.py').read_text())
        node = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == '_result_certificate_set')
        namespace = dict(frappe=self.h.frappe, json=json, hashlib=hashlib, cint=lambda value:int(value or 0))
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'certificate_process.py', 'exec'), namespace)
        self.h.master.certificate_output_rules[0].certificate_type = 'CERT'
        before = copy.deepcopy(self.h.data)
        result = namespace['_result_certificate_set'](self.h.master, None, create=False)
        self.assertIsNone(result)
        self.assertEqual(self.h.data, before)

    def test_claim_time_queries_use_current_genealogy_without_locking_another_run(self):
        self.start(self.acknowledgement(self.preview()))
        with patch.object(self.h.frappe.db, 'sql', wraps=self.h.frappe.db.sql) as sql:
            self.report()
        queries = [call.args[0] for call in sql.call_args_list if '/* certificate genealogy current */' in call.args[0]]
        self.assertTrue(queries)
        self.assertTrue(all(query.endswith('for update nowait') for query in queries))
        self.assertTrue(all('tabCFG Process Certificate Run' not in query for query in queries))

    def test_standalone_ack_never_bypasses_the_existing_expiry_gate(self):
        self.start(self.acknowledgement(self.preview()))
        with self.assertRaisesRegex(ValueError, 'Printed Expiry'):
            self.h.process.report_certificate_process_progress('CERT-CYCLE', 5, output_tag_scan='103-26',
                printed_expiry='2028-06-30', event_token='DIFFERENT-EXPIRY', operator_session_token='TOKEN')
        self.assertFalse(self.h.data[base.OUTPUT])
        self.assertFalse(self.h.data[base.PROGRESS])

    def test_busy_genealogy_rejects_before_claim_without_reclassifying_it_as_unknown(self):
        self.start(self.acknowledgement(self.preview()))
        original = self.h.frappe.db.sql
        def busy(query, *args, **kwargs):
            if '/* certificate genealogy current */' in query:
                raise OSError(1205, 'NOWAIT busy')
            return original(query, *args, **kwargs)
        with patch.object(self.h.frappe.db, 'sql', side_effect=busy):
            with self.assertRaisesRegex(self.h.pool.CertificateGenealogyBusyError, 'being updated'):
                self.report()
        self.assertFalse(self.h.data[base.OUTPUT])
        self.assertFalse(self.h.data[base.PROGRESS])

    def test_old_run_still_cannot_claim_unverified_active_stock_by_direct_api(self):
        self.h.run.db_set('output_destination_json', None)
        self.h.subject.start_inputs(self.run_doc(), self.h.master, self.rows, 'START', self.h.profile, self.h.session)
        self.h.data[base.HU]['103-26'].origin_reference_doctype = None
        self.h.data[base.HU]['103-26'].origin_reference_name = None
        with self.assertRaisesRegex(ValueError, 'cannot be verified'):
            self.report()
        self.assertFalse(self.h.data[base.OUTPUT])
