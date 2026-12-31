"""Incremental output onto pending/active tags, using real Certificate services.

The existing source/binding harness supplies the ERP boundary; live native
controllers and scanner acceptance remain part of TEST_CERTIFICATE_SHARED_INPUTS.
"""
import ast
import copy
import threading
from concurrent.futures import ThreadPoolExecutor
import types
from unittest.mock import Mock

from cfg_kanban.tests import test_certificate_inputs as base
from cfg_kanban.tests.test_certificate_inputs import Harness, Row, HU, OUTPUT, INPUT, RUN, PROGRESS


class CertificateOutputTopupTests(Harness):
    def setUp(self):
        super().setUp()
        # Restore the real unused-tag guard: this reproduces the reported error,
        # rather than accepting an active tag through a mocked range check.
        path = base.ROOT/'services/certificate_process.py'
        node = next(n for n in ast.parse(path.read_text()).body
                    if isinstance(n, ast.FunctionDef) and n.name == '_validate_pending_unused_output_tag')
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), str(path), 'exec'), self.process.__dict__)
        def resolve(code):
            name = 'BIN' if code == 'BIN-UUID' else code
            if name in self.data[HU]:
                return dict(identity_type='Handling Unit', name=name, visible_code=name)
            return dict(identity_type='Registered Tag Identity', name=code,
                        issued_company='CO', tag_role='Main', state='Unused')
        self.process.resolve_logistics_scan = resolve
        output = self.modules['cfg_kanban.services.output_declarations']
        output.canonical_output_code = lambda code: resolve(code).get('visible_code', code)
        self.stock('BIN', 40, tag_kind='Main Stock Tag')
        self.data[HU]['BIN'].process_certificate_set = 'RESULT'
        # Existing-stock top-up fixtures now prove one original WO on both
        # sides. Unknown genealogy has its own new rejection regressions.
        self.data['Work Order']['WO'].update(company='CO', production_item='ITEM')
        for unit in ('STOCK', 'BIN'):
            self.add(base.DECL, unit+'-ORIGIN', status='Posted', work_order='WO', handling_unit=unit, qty=1)

        self.add('CFG Process Certificate Set', 'RESULT', members=[Row(certificate_type='CERT', revision_snapshot=1)])
        self.snapshot = lambda unit: {field: unit.get(field) for field in
            ('name', 'handling_unit_id', 'item_code', 'stock_uom', 'inventory_company', 'current_warehouse',
             'batch_no', 'process_certificate_set', 'expiry_date', 'work_order', 'origin_reference_name')}
        identity = types.SimpleNamespace(identity_snapshot=self.snapshot,
            _expiry=lambda snapshot: str(snapshot.get('expiry_date') or '')[:10],
            certificate_requirement_covered=Mock(return_value=True))
        self.modules['cfg_kanban.services.logistics_stock_identity'] = identity
        import sys
        sys.modules['cfg_kanban.services.logistics_stock_identity'] = identity
        # patch.dict installed in Harness restores this module after each test.
        self.data['Item'] = {'ITEM': Row(name='ITEM', has_serial_no=0)}
        original_sql = self.frappe.db.sql
        def sql(query, args=None, as_dict=False):
            if "and output_tag_mode='Merge Existing'" in query:
                return [Row(name=row.name) for row in self.data[OUTPUT].values()
                    if row.get('handling_unit') in args and row.get('status') == 'Pending'
                    and row.get('output_tag_mode') == 'Merge Existing' and row.get('active_tag_key')]
            return original_sql(query, args, as_dict=as_dict)
        self.frappe.db.sql = sql

        original_quantity = self.subject.post_quantity_event
        def guarded_quantity(**kwargs):
            if kwargs['idempotency_key'] not in self.ledger:
                self.subject.assert_no_pending_output_movement(sorted({kwargs.get(field) for field in
                    ('source_handling_unit', 'destination_handling_unit') if kwargs.get(field)}))
            return original_quantity(**kwargs)
        self.subject.post_quantity_event = guarded_quantity


    def settle(self):
        self.process.close_consolidated_certificate_process('CERT-CYCLE', operator_session_token='TOKEN')
        self.process.submit_certificate_process('RUN', operator_session_token='TOKEN')

    def test_five_piece_topup_waits_for_the_exact_75_piece_draft_manufacture(self):
        # Synthetic ERP boundary: 25 posted, 5 certified, 75 still in a Draft.
        self.data['Work Order']['WO'].qty=100
        self.data[HU]['STOCK'].update(current_qty=25,available_qty=25,
            origin_reference_doctype='Stock Entry',origin_reference_name='MAN-25')
        self.add('Stock Entry','MAN-25',docstatus=1,purpose='Manufacture',work_order='WO',fg_completed_qty=25,items=[])
        self.start([dict(scan_value='STOCK',qty=5)])
        self.report(5,'OUT','POSTED-FIVE');self.settle()
        first=copy.deepcopy(self.data[RUN]['RUN'])
        self.assertEqual(self.data[HU]['OUT'].current_qty,5)
        self.assertEqual(self.data[HU]['STOCK'].current_qty,20)
        self.data[base.DECL]['DECL'].update(qty=75,status='Bound to Draft',stock_entry='MAN-75')
        draft=self.add('Stock Entry','MAN-75',docstatus=0,purpose='Manufacture',work_order='WO',fg_completed_qty=75,items=[])
        second=self.add(RUN,'SECOND',**{k:v for k,v in first.items() if k not in ('doctype','name')})
        second.db_set(dict(status='Ready',kanban_cycle='NEXT-CYCLE',selected_qty=0,good_qty=0,reject_qty=0,
            output_handling_unit=None,pending_output_tag_code=None,repack_stock_entry=None,
            inputs_closed=0,completed_on=None,start_fingerprint=None))
        self.add('CFG Kanban Cycle','NEXT-CYCLE',status='Released',kanban_master='CERT',kanban_card='CARD')
        self.start([dict(scan_value='MESH',qty=5)],run=second)
        self.process.report_certificate_process_progress('NEXT-CYCLE',5,output_tag_scan='OUT',
            event_token='PENDING-FIVE',operator_session_token='TOKEN')
        before_entries=len(self.data['Stock Entry'])
        for _ in range(2):
            result=self.process.close_consolidated_certificate_process('NEXT-CYCLE',operator_session_token='TOKEN')
            self.assertEqual(result['run']['status'],'Awaiting Source ERP Stock')
            self.assertIsNone(result['run'].get('repack_stock_entry'))
            self.assertEqual(self.data[HU]['OUT'].current_qty,5)
            self.assertEqual(len(self.data['Stock Entry']),before_entries)
        self.assertEqual(self.data[RUN]['RUN'],first)
        self.assertEqual(self.data[base.DECL]['DECL'].qty,75)
        self.assertEqual(draft.fg_completed_qty,75)
        # Simulate exact submitted Manufacture feedback, not another stock source.
        draft.db_set('docstatus',1)
        self.stock('MADE',75,origin_reference_name='MAN-75',origin_reference_row='FG-75')
        self.trace=Row(lines=[Row(name='TL-75',status='Confirmed',handling_unit='MADE',qty=75,stock_entry_detail='FG-75')])
        self.frappe.db.set_value(base.DECL,'DECL',dict(status='Posted',stock_entry='MAN-75',material_trace_line='TL-75',handling_unit='MADE'))
        self.subject.bind_declared_inputs(draft)
        ready=self.process.close_consolidated_certificate_process('NEXT-CYCLE',operator_session_token='TOKEN')
        self.assertEqual(ready['run']['status'],'Awaiting ERP Submission')
        entry=self.frappe.get_doc('Stock Entry',ready['run']['repack_stock_entry'])
        self.assertEqual([row.qty for row in entry.items],[5,5])
        self.assertEqual(self.data[HU]['OUT'].current_qty,5)
        for _ in range(2):self.process.submit_certificate_process('SECOND',operator_session_token='TOKEN')
        self.assertEqual(self.data[HU]['OUT'].current_qty,10)
        self.assertEqual(self.data[HU]['MADE'].current_qty,70)
        self.assertEqual(self.data[HU]['STOCK'].current_qty,20)
        self.assertEqual(self.data[RUN]['RUN'],first)

    def test_repeated_micro_lots_reuse_one_pending_group_and_retry_once(self):
        self.start([dict(scan_value='STOCK', qty=100)])
        self.report(5, 'OUT', 'P1'); self.report(5, 'OUT', 'P2'); self.report(5, 'OUT', 'P2')
        self.assertEqual(len(self.data[OUTPUT]), 1)
        self.assertEqual(len(self.data[PROGRESS]), 2)
        self.assertNotIn('OUT', self.data[HU])
        self.settle()
        self.assertEqual(self.data[HU]['OUT'].current_qty, 10)
        self.assertEqual(self.data[HU]['STOCK'].current_qty, 90)

    def test_existing_active_output_accumulates_only_after_submitted_repack(self):
        self.start([dict(scan_value='STOCK', qty=100)])
        origin = copy.deepcopy(self.data[HU]['BIN'])
        self.report(5, 'BIN', 'P1'); self.report(5, 'BIN', 'P2')
        group = next(iter(self.data[OUTPUT].values()))
        self.assertEqual(group.output_tag_mode, 'Merge Existing')
        self.assertEqual(group.output_tag_qty_before, 40)
        self.assertEqual(self.data[HU]['BIN'], origin)
        self.assertEqual(self.data[RUN]['RUN'].good_qty, 10)
        self.process.close_consolidated_certificate_process('CERT-CYCLE', operator_session_token='TOKEN')
        entry = self.frappe.get_doc('Stock Entry', self.data[RUN]['RUN'].repack_stock_entry)
        self.assertEqual([row.qty for row in entry.items], [10, 10])
        self.assertEqual(self.data[HU]['BIN'].current_qty, 40)
        self.process.submit_certificate_process('RUN', operator_session_token='TOKEN')
        self.assertEqual(self.data[HU]['BIN'].current_qty, 50)
        self.assertEqual(self.data[HU]['STOCK'].current_qty, 90)
        self.assertEqual(len(self.data[HU]), 2)
        before = len(self.ledger)
        self.process.submit_certificate_process('RUN', operator_session_token='TOKEN')
        self.assertEqual(self.data[HU]['BIN'].current_qty, 50)
        self.assertEqual(len(self.ledger), before)
        self.assertTrue(any(row['event_type'] == 'Merge' and row['destination_handling_unit'] == 'BIN' for row in self.ledger.values()))

    def test_uuid_and_visible_code_share_one_destination_claim(self):
        self.start([dict(scan_value='STOCK', qty=100)])
        self.report(5, 'BIN-UUID', 'P1'); self.report(5, 'BIN', 'P2')
        self.assertEqual(len(self.data[OUTPUT]), 1)
        self.assertEqual({r.output_tag_code for r in self.data[PROGRESS].values()}, {'BIN'})
        self.settle()
        self.assertEqual(self.data[HU]['BIN'].current_qty, 50)

    def test_pending_digital_source_topup_waits_for_its_exact_manufacture(self):
        self.start([dict(scan_value='MESH', qty=100)])
        self.report(5, 'BIN', 'P1'); self.report(5, 'BIN', 'P2')
        self.process.close_consolidated_certificate_process('CERT-CYCLE', operator_session_token='TOKEN')
        self.assertEqual(self.data[RUN]['RUN'].status, 'Awaiting Source ERP Stock')
        self.assertEqual(self.data[HU]['BIN'].current_qty, 40)
        self.assertFalse(self.data.get('Stock Entry'))
        self.process._issue_output_certificates.assert_not_called()
        self.post_source(); self.settle()
        self.assertEqual(self.data[HU]['BIN'].current_qty, 50)
        self.assertEqual(self.data[HU]['MADE'].current_qty, 90)

    def test_existing_and_new_outputs_remain_separate_in_one_run(self):
        self.start([dict(scan_value='STOCK', qty=100)])
        self.report(5, 'BIN', 'P1'); self.report(5, 'NEW', 'P2'); self.report(5, 'BIN', 'P3')
        self.settle()
        self.assertEqual(self.data[HU]['BIN'].current_qty, 50)
        self.assertEqual(self.data[HU]['NEW'].current_qty, 5)
        self.assertEqual(self.data[HU]['STOCK'].current_qty, 85)
        self.assertEqual(self.process._issue_output_certificates.call_count, 2)

    def test_previous_run_output_can_be_used_by_a_later_run(self):
        self.start([dict(scan_value='STOCK', qty=100)]); self.report(5, 'OUT', 'P1'); self.settle()
        first_run = copy.deepcopy(self.data[RUN]['RUN'])
        first_progress = copy.deepcopy(self.data[PROGRESS])
        second = self.add(RUN, 'SECOND', **{k:v for k,v in first_run.items() if k not in ('doctype','name')})
        second.db_set(dict(status='Ready', selected_qty=0, good_qty=0, reject_qty=0,
            output_handling_unit=None, pending_output_tag_code=None, repack_stock_entry=None,
            inputs_closed=0, completed_on=None, start_fingerprint=None))
        self.start([dict(scan_value='STOCK', qty=10)], run=second)
        identity = self.subject.output_identity(second, 'OUT', 'RESULT', None, None)
        self.assertEqual(identity['mode'], 'Merge Existing')
        self.assertEqual(identity['handling_unit'], 'OUT')
        self.assertEqual(identity['qty_before'], 5)
        self.assertEqual(len(self.data[OUTPUT]), 2)
        self.assertEqual(self.data[RUN]['RUN'], first_run)
        self.assertEqual(self.data[PROGRESS], first_progress)

    def test_incompatible_stock_and_ineligible_tag_types_are_rejected(self):
        self.start([dict(scan_value='STOCK', qty=100)])
        original = copy.deepcopy(self.data[HU]['BIN'])
        changes = [('item_code','OTHER'), ('stock_uom','Kg'), ('inventory_company','OTHER'),
            ('current_warehouse','OTHER'), ('batch_no','B2'), ('process_certificate_set','OTHER'),
            ('tag_kind','Child Stock Tag'), ('virtual_content',1), ('rotation_excluded',1),
            ('identity_state','Void'), ('quality_state','Hold'), ('current_qty',0), ('reserved_qty',1)]
        for field, value in changes:
            with self.subTest(field=field):
                self.data[HU]['BIN'].update(original); self.data[HU]['BIN'][field] = value
                with self.assertRaises(ValueError): self.report(5, 'BIN', 'P1')
                self.assertFalse(self.data[OUTPUT]); self.assertFalse(self.data[PROGRESS])
        self.data[HU]['BIN'].update(original)

    def test_source_tag_cannot_be_topup_destination_even_if_compatible(self):
        self.data[HU]['STOCK'].update(tag_kind='Main Stock Tag', process_certificate_set='RESULT')
        self.start([dict(scan_value='STOCK', qty=100)])
        with self.assertRaises(ValueError): self.report(5, 'STOCK', 'P1')
        self.assertFalse(self.data[OUTPUT])

    def test_revoked_expired_or_undercovered_existing_stock_is_not_recertified_by_topup(self):
        self.start([dict(scan_value='STOCK', qty=100)])
        self.modules['cfg_kanban.services.logistics_stock_identity'].certificate_requirement_covered.return_value = False
        with self.assertRaisesRegex(ValueError, 'certificate evidence'): self.report(5, 'BIN', 'P1')
        self.assertFalse(self.data[OUTPUT])

    def test_different_printed_expiry_is_rejected_without_new_evidence(self):
        self.data[HU]['BIN'].expiry_date = '2027-01-01'
        self.start([dict(scan_value='STOCK', qty=100)])
        with self.assertRaisesRegex(ValueError, 'Printed Expiry'):
            self.process.report_certificate_process_progress('CERT-CYCLE', 5, output_tag_scan='BIN', printed_expiry='2028-01-01', event_token='P1', operator_session_token='TOKEN')
        self.assertFalse(self.data[OUTPUT])

    def test_later_destination_changes_are_checked_on_report_close_and_native_submit(self):
        self.start([dict(scan_value='STOCK', qty=100)]); self.report(5, 'BIN', 'P1')
        self.data[HU]['BIN'].current_qty = 39
        with self.assertRaisesRegex(ValueError, 'changed'): self.report(5, 'BIN', 'P2')
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.process.close_consolidated_certificate_process('CERT-CYCLE', operator_session_token='TOKEN')
        self.data[HU]['BIN'].current_qty = 40
        self.process.close_consolidated_certificate_process('CERT-CYCLE', operator_session_token='TOKEN')
        self.data[HU]['BIN'].expiry_date = '2027-01-01'
        entry = self.frappe.get_doc('Stock Entry', self.data[RUN]['RUN'].repack_stock_entry)
        with self.assertRaisesRegex(ValueError, 'changed'): self.subject.validate_repack(entry)
        self.assertEqual(entry.docstatus, 0)
        self.process._issue_output_certificates.assert_not_called()

    def test_other_shared_run_cannot_claim_same_active_destination(self):
        self.start([dict(scan_value='STOCK', qty=100)]); self.report(5, 'BIN', 'P1')
        other = self.add(RUN, 'OTHER', **{k:v for k,v in self.data[RUN]['RUN'].items() if k not in ('doctype','name')})
        with self.assertRaisesRegex(ValueError, 'claimed'):
            self.subject.output_identity(other, 'BIN', 'RESULT', None, None)

    def test_legacy_and_shared_output_claims_exclude_each_other(self):
        self.start([dict(scan_value='STOCK', qty=100)])
        legacy = self.add(RUN, 'LEGACY', output_claim_key='HU:BIN')
        with self.assertRaisesRegex(ValueError, 'claimed'): self.report(5, 'BIN', 'P1')
        legacy.db_set('output_claim_key', None)
        self.report(5, 'BIN', 'P2')
        with self.assertRaisesRegex(ValueError, 'pending Certificate'):
            self.process._claim_output_identity(legacy, dict(pending_code=None, handling_unit='BIN'))

    def test_cancellation_releases_claim_without_voiding_existing_stock(self):
        self.start([dict(scan_value='STOCK', qty=100)]); self.report(5, 'BIN', 'P1')
        self.subject.cancel_inputs(self.frappe.get_doc(RUN, 'RUN'), 'Mistake', self.profile, self.session)
        self.assertEqual(self.data[HU]['BIN'].current_qty, 40)
        self.assertEqual(self.data[HU]['BIN'].identity_state, 'Active')
        self.assertIsNone(next(iter(self.data[OUTPUT].values())).active_tag_key)
        self.assertEqual(self.data[HU]['STOCK'].reserved_qty, 0)

    def test_recovery_removes_only_this_topup_and_preserves_prior_stock(self):
        self.start([dict(scan_value='STOCK', qty=100)]); self.report(5, 'BIN', 'P1'); self.settle()
        run = self.frappe.get_doc(RUN, 'RUN')
        self.assertIsNone(self.subject.recovery_blocker(run))
        self.subject.recover_projection(Row(name='REC', previous_run_status='Completed'), run)
        self.assertEqual(self.data[HU]['BIN'].current_qty, 40)
        self.assertEqual(self.data[HU]['BIN'].process_certificate_set, 'RESULT')
        self.assertEqual(self.data[HU]['BIN'].identity_state, 'Active')
        self.assertEqual(self.data[HU]['STOCK'].current_qty, 100)

    def test_native_repack_rejects_changed_topup_quantity(self):
        self.start([dict(scan_value='STOCK', qty=100)]); self.report(5, 'BIN', 'P1')
        self.process.close_consolidated_certificate_process('CERT-CYCLE', operator_session_token='TOKEN')
        entry = self.frappe.get_doc('Stock Entry', self.data[RUN]['RUN'].repack_stock_entry)
        entry.items[-1].qty = 40
        with self.assertRaises(ValueError): self.subject.validate_repack(entry)
        self.assertEqual(self.data[HU]['BIN'].current_qty, 40)

    def test_parallel_runs_have_one_winner_for_one_existing_output_tag(self):
        other = self.add(RUN, 'OTHER', **{k:v for k,v in self.data[RUN]['RUN'].items() if k not in ('doctype','name')})
        self.start([dict(scan_value='STOCK', qty=50)])
        self.start([dict(scan_value='STOCK', qty=50)], run=other)
        start = threading.Barrier(2)
        def lock_identity(code):
            self.subject._lock(HU, code)
        self.modules['cfg_kanban.services.output_declarations'].lock_identity = lock_identity
        def claim(name):
            self.local.transaction = True; self.local.held = []
            try:
                start.wait(timeout=3)
                self.subject.output_identity(self.frappe.get_doc(RUN, name), 'BIN', 'RESULT', None, None)
                return 'claimed'
            except ValueError as error:
                self.assertIn('claimed', str(error)); return 'denied'
            finally:
                for lock in reversed(self.local.held): lock.release()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(claim, ['RUN', other.name]))
        self.assertEqual(sorted(results), ['claimed', 'denied'])
        self.assertEqual(len(self.data[OUTPUT]), 1)
        self.assertEqual(self.data[HU]['BIN'].current_qty, 40)

    def test_existing_output_from_cancelled_native_stock_is_rejected(self):
        self.start([dict(scan_value='STOCK', qty=100)])
        self.add('Stock Entry', 'CANCELLED', docstatus=2, purpose='Repack', items=[])
        self.data[HU]['BIN'].update(origin_reference_doctype='Stock Entry', origin_reference_name='CANCELLED')
        with self.assertRaisesRegex(ValueError, 'not submitted'): self.report(5, 'BIN', 'P1')
        self.assertFalse(self.data[OUTPUT])

    def test_nonfirst_prior_output_group_keeps_its_own_expiry(self):
        self.start([dict(scan_value='STOCK', qty=100)])
        self.add(OUTPUT, 'PRIOR', status='ERP Posted', certificate_process_run='OLDER', handling_unit='BIN',
            result_certificate_set='RESULT', printed_expiry='2027-01-01', good_qty=40)
        with self.assertRaisesRegex(ValueError, 'Printed Expiry'):
            self.process.report_certificate_process_progress('CERT-CYCLE', 5, output_tag_scan='BIN', printed_expiry='2028-01-01', event_token='P1', operator_session_token='TOKEN')
        self.assertEqual(len(self.data[OUTPUT]), 1)

    def test_pending_output_activated_outside_its_run_cannot_silently_turn_into_a_merge(self):
        self.start([dict(scan_value='STOCK', qty=100)]); self.report(5, 'OUT', 'P1')
        self.stock('OUT', 5, tag_kind='Main Stock Tag')
        self.data[HU]['OUT'].process_certificate_set = 'RESULT'
        with self.assertRaisesRegex(ValueError, 'no longer covered'): self.report(5, 'OUT', 'P2')
        with self.assertRaisesRegex(ValueError, 'no longer covered'):
            self.process.close_consolidated_certificate_process('CERT-CYCLE', operator_session_token='TOKEN')
        self.assertEqual(self.data[RUN]['RUN'].good_qty, 5)

    def test_pending_topup_tag_cannot_be_reserved_or_moved_by_other_work(self):
        self.start([dict(scan_value='STOCK', qty=100)]); self.report(5, 'BIN', 'P1')
        with self.assertRaisesRegex(ValueError, 'pending Certificate'):
            self.subject.assert_no_pending_output_movement(['BIN'])
        self.assertEqual(self.data[HU]['BIN'].current_qty, 40)
        self.subject.cancel_inputs(self.frappe.get_doc(RUN, 'RUN'), 'Cancelled', self.profile, self.session)
        self.subject.assert_no_pending_output_movement(['BIN'])

    def test_quantity_ledger_checks_hold_before_any_new_balance_update(self):
        path = base.ROOT/'services/logistics_foundation.py'
        node = next(n for n in ast.parse(path.read_text()).body
                    if isinstance(n, ast.FunctionDef) and n.name == 'post_quantity_event')
        updates = Mock(return_value={})
        namespace = dict(frappe=self.frappe, flt=lambda value:float(value or 0),
            now_datetime=lambda:'2026-12-17 10:00:00', _existing_ledger=lambda key:None,
            event_deltas=lambda *args,**kwargs:{}, _require_event_endpoints=Mock(),
            _lock_handling_units=Mock(), _calculate_updates=updates)
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), str(path), 'exec'), namespace)
        self.start([dict(scan_value='STOCK', qty=100)]); self.report(5, 'BIN', 'P1')
        for event in ('Reserve','Consume','Merge','Split','Location Transfer'):
            with self.subTest(event=event), self.assertRaisesRegex(ValueError, 'pending Certificate'):
                namespace['post_quantity_event'](event_type=event, qty=1, stock_uom='Nos',
                    idempotency_key='OTHER:'+event, source_handling_unit='BIN')
        updates.assert_not_called()

    def test_certificate_block_merge_policy_requires_a_separate_output(self):
        self.add('CFG Process Certificate Type', 'CERT', merge_policy='Block Merge')
        self.start([dict(scan_value='STOCK', qty=100)])
        with self.assertRaisesRegex(ValueError, 'policy blocks'): self.report(5, 'BIN', 'P1')
        self.assertFalse(self.data[OUTPUT]); self.assertFalse(self.data[PROGRESS])
        self.report(5, 'NEW', 'P2')
        self.assertEqual(len(self.data[OUTPUT]), 1)

    def test_pending_movement_predicate_executes_against_real_sql(self):
        import sqlite3
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('create table `tabCFG Certificate Output` (name text, handling_unit text, status text, output_tag_mode text, active_tag_key text)')
        db.executemany('insert into `tabCFG Certificate Output` values (?,?,?,?,?)', [
            ('LIVE','BIN','Pending','Merge Existing','KEY'),
            ('OLD','OTHER','ERP Posted','Merge Existing',None),
            ('CANCELLED','OTHER','Cancelled','Merge Existing','KEY2'),
            ('RELEASED','OTHER','Pending','Merge Existing',None),
            ('NEW','OTHER','Pending','New Tag','KEY3')])
        def sql(query,args=None,as_dict=False):
            rows = db.execute(query.replace('%s','?').replace(' for update',''), args).fetchall()
            return [Row(name=row[0]) for row in rows]
        self.frappe.db.sql = sql
        self.subject.assert_no_pending_output_movement(['OTHER'])
        with self.assertRaisesRegex(ValueError, 'pending Certificate'):
            self.subject.assert_no_pending_output_movement(['BIN','OTHER'])
        mark = self.subject.ACTIVATING.set('LIVE')
        try: self.subject.assert_no_pending_output_movement(['BIN','OTHER'])
        finally: self.subject.ACTIVATING.reset(mark)
        self.assertIsNone(self.subject.ACTIVATING.get())
