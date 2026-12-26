"""Execute real Repack release/activation with inherited fields and optional dates.

The existing fixture supplies ERP/stock adapters, not a live transaction engine.
Native site submission/rollback remains a separate acceptance check.
"""
import ast
from datetime import date, datetime
import importlib.util
import json
import sys
from unittest.mock import patch

from cfg_kanban.services import finished_certificate_model as model
from cfg_kanban.tests.test_certificate_inputs import Harness, ROOT, RUN, HU, Row


class OptionalExpiryTests(Harness):
    def setUp(self):
        super().setUp()
        utils = self.modules['frappe.utils']
        utils.getdate = lambda value=None: date.fromisoformat(str(value or '2026-12-26')[:10])
        utils.get_datetime = lambda value: datetime.fromisoformat(str(value))
        utils.today = lambda: '2026-12-26'
        spec = importlib.util.spec_from_file_location('cfg_optional_expiry_data', ROOT/'services/finished_certificate_data.py')
        self.finished = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.finished)
        import cfg_kanban.services as services
        patcher = patch.object(services, 'finished_certificate_data', self.finished, create=True)
        patcher.start(); self.addCleanup(patcher.stop)
        patcher = patch.dict(sys.modules, {'cfg_kanban.services.finished_certificate_data': self.finished})
        patcher.start(); self.addCleanup(patcher.stop)
        original = self.Doc.insert
        def controlled_insert(doc, **kwargs):
            if doc.doctype == HU and doc.get('inherited_certificate_data_json'):
                self.finished.validate_new_tag(doc)
            return original(doc, **kwargs)
        patcher = patch.object(self.Doc, 'insert', controlled_insert)
        patcher.start(); self.addCleanup(patcher.stop)
        field = dict(key='PRINT:output_serial', field_key='output_serial', label='Output Serial',
            data_type='Data', value_scope='Per Report', target_field='certificate_data',
            reports=[dict(value='001234', certificate_progress='PRINT-PROGRESS')])
        self.payload = model.combine(None, [field], dict(declaration='SOURCE-DECL',
            stock_entry='SOURCE-MANUFACTURE', received_qty=100, evidence_hash='SOURCE-HASH'))

    def inherited_source(self, expiry=None):
        self.data[HU]['STOCK'].update(inherited_certificate_data_json=json.dumps(self.payload), expiry_date=expiry)

    def prepare(self, qty=10):
        self.start([dict(scan_value='STOCK', qty=qty)])
        self.report(qty)
        self.process.close_consolidated_certificate_process('CERT-CYCLE', operator_session_token='TOKEN')
        return self.frappe.get_doc('Stock Entry', self.data[RUN]['RUN'].repack_stock_entry)

    def test_submit_feedback_releases_non_date_fields_without_inventing_expiry(self):
        self.inherited_source()
        entry = self.prepare()
        self.assertEqual(entry.docstatus, 0)
        self.assertNotIn('OUT', self.data[HU])
        # Execute the real on_submit routing as well as release_outputs and activation.
        node = next(n for n in ast.parse((ROOT/'integrations/erp_feedback.py').read_text()).body
            if isinstance(n, ast.FunctionDef) and n.name == 'on_stock_entry_submit')
        scope = {'frappe': self.frappe}
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'erp_feedback.py', 'exec'), scope)
        entry.db_set('docstatus', 1)
        scope['on_stock_entry_submit'](entry)
        output = self.data[HU]['OUT']
        self.assertEqual(self.data[RUN]['RUN'].status, 'Completed')
        self.assertIsNone(output.expiry_date)
        self.assertEqual(json.loads(output.inherited_certificate_data_json), self.payload)
        self.assertEqual(output.current_qty, 10)
        self.assertEqual(self.data[HU]['STOCK'].current_qty, 90)
        self.assertEqual(self.process._issue_output_certificates.call_count, 1)
        before = (len(self.ledger), len(self.data['Stock Entry']))
        scope['on_stock_entry_submit'](entry)
        self.assertEqual((len(self.ledger), len(self.data['Stock Entry'])), before)
        self.assertEqual(self.data[HU]['OUT'].current_qty, 10)
        self.assertEqual(self.process._issue_output_certificates.call_count, 1)

    def test_draft_repack_does_not_activate_or_issue_any_output(self):
        self.inherited_source()
        self.prepare()
        self.process.reconcile_certificate_process('RUN')
        self.assertNotIn('OUT', self.data[HU])
        self.assertEqual(self.data[RUN]['RUN'].status, 'Awaiting ERP Submission')
        self.process._issue_output_certificates.assert_not_called()

    def test_inherited_expiry_is_retained_on_exact_submitted_output(self):
        self.inherited_source('2027-06-30')
        self.prepare().submit()
        self.assertEqual(self.data[HU]['OUT'].expiry_date, '2027-06-30')
        self.assertEqual(json.loads(self.data[HU]['OUT'].inherited_certificate_data_json), self.payload)

    def test_output_activation_chooses_earliest_available_date_without_altering_fields(self):
        for index, (inherited, printed, expected) in enumerate([
                (None, None, None), ('', '', None),
                (None, date(2027, 7, 31), '2027-07-31'),
                ('2027-06-30', None, '2027-06-30'),
                (date(2027, 6, 30), '2027-07-31', '2027-06-30'),
                ('2027-07-31', datetime(2027, 6, 30, 12), '2027-06-30')]):
            with self.subTest(inherited=inherited, printed=printed):
                run = Row(self.data[RUN]['RUN'], pending_output_tag_code='OUT-'+str(index),
                    inherited_certificate_data_json=json.dumps(self.payload),
                    inherited_expiry_date=inherited, printed_expiry=printed, good_qty=10)
                output = self.process._activate_output_unit(run, None)
                self.assertEqual(output.expiry_date, expected)
                self.assertEqual(json.loads(output.inherited_certificate_data_json), self.payload)

    def test_legacy_source_inheritance_preserves_exact_source_fields_without_a_date(self):
        self.inherited_source()
        run = Row(self.data[RUN]['RUN'], pending_output_tag_code='LEGACY', good_qty=10,
            inherited_certificate_data_json=None, inherited_expiry_date=None, printed_expiry=None)
        output = self.process._activate_output_unit(run, self.frappe.get_doc(HU, 'STOCK'))
        self.assertIsNone(output.expiry_date)
        self.assertEqual(json.loads(output.inherited_certificate_data_json), self.payload)

    def test_invalid_inherited_snapshot_still_rejects_submission(self):
        self.inherited_source()
        entry = self.prepare()
        corrupted = json.loads(self.data[HU]['STOCK'].inherited_certificate_data_json)
        corrupted['fields'][0]['reports'][0]['value'] = 'CHANGED'
        self.data[HU]['STOCK'].inherited_certificate_data_json = json.dumps(corrupted)
        with self.assertRaisesRegex(ValueError, 'snapshot is invalid'):
            entry.submit()
        self.assertNotIn('OUT', self.data[HU])
        self.process._issue_output_certificates.assert_not_called()

    def test_legacy_outputs_without_inheritance_keep_existing_expiry_behaviour(self):
        run = Row(self.data[RUN]['RUN'], pending_output_tag_code='LEGACY-NO-DATA',
            inherited_certificate_data_json=None, printed_expiry='2027-06-30', good_qty=10)
        output = self.process._activate_output_unit(run, None)
        self.assertIsNone(output.expiry_date)
        self.assertIsNone(output.inherited_certificate_data_json)
