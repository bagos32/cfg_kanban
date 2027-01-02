"""Read-only projection contracts, using real code and explicit native-read doubles."""
import ast
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Row(dict):
    def __getattr__(self, key):
        return self.get(key)

    def __setattr__(self, key, value):
        self[key] = value


def load(path, namespace):
    tree = ast.parse((ROOT / path).read_text())
    tree.body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
    exec(compile(tree, path, 'exec'), namespace)
    return namespace


class FollowupTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.hidden = set()
        self.data = {}
        self.frappe = Row(_dict=Row, PermissionError=PermissionError,
            get_meta=lambda dt: Row(has_field=lambda field: True),
            throw=lambda message: (_ for _ in ()).throw(ValueError(message)))
        self.service = load('services/workstation_followups.py', dict(frappe=self.frappe, flt=lambda v: float(v or 0)))
        self.profile = Row(view_type='Station Display', company='A', show_output_followups=1,
            warehouse=None, customer=None, item_group=None, production_line=None)
        self.add('CFG Kanban Master', 'MASTER', company='A', item_code='FG', stock_uom='Nos',
            control_type='Production', enable_station_output_declarations=1, output_packing_workstation='WASH')
        self.add('CFG Kanban Cycle', 'OWNER', company='A', kanban_master='MASTER', work_order='WO',
            item_code='FG', status='Waiting FG Receipt', source_warehouse='RAW', destination_warehouse='F02', sales_order=None)
        self.add('Work Order', 'WO', company='A', production_item='FG', qty=100, produced_qty=0,
            status='In Process', docstatus=1, cfg_kanban_cycle='OWNER')
        self.add('Work Order Operation', 'OP-1', parent='WO', idx=1, sequence_id=1, operation='Packing')
        self.add('Work Order Operation', 'OP-2', parent='WO', idx=2, sequence_id=2, operation='Washing')
        self.add('Job Card', 'EARLY', work_order='WO', operation='Packing', operation_id='OP-1',
            workstation='PACK', total_completed_qty=1000, docstatus=1)
        self.add('Job Card', 'FINAL', work_order='WO', operation='Washing', operation_id='OP-2',
            workstation='WASH', total_completed_qty=100, docstatus=1)
        self.add('Item', 'FG', item_name='Washed output', item_group='Food', stock_uom='Nos')
        self.declare('OUT', 25)

    def add(self, doctype, name, **values):
        row = Row(name=name, **values)
        self.data.setdefault(doctype, {})[name] = row
        return row

    def declare(self, name, qty, status='Declared', station='WASH', entry=None):
        return self.add('CFG Kanban Output Declaration', name, qty=qty, status=status, stock_entry=entry,
            company='A', kanban_master='MASTER', kanban_cycle='OWNER', work_order='WO', workstation=station,
            item_code='FG', stock_uom='Nos', warehouse='F02', tag_code='', container_code='MESH_3')

    def read(self, doctype, fields, filters, **kwargs):
        self.calls.append((doctype, fields, filters, kwargs))
        if doctype == 'Work Order Operation':
            self.assertEqual(kwargs, {'parent_doctype': 'Work Order'})
        def match(row):
            for key, value in filters.items():
                actual = row.get(key)
                if isinstance(value, list):
                    op, wanted = value
                    if op == 'in' and actual not in wanted:
                        return False
                    if op == 'not in' and actual in wanted:
                        return False
                    if op == '<' and not actual < wanted:
                        return False
                elif actual != value:
                    return False
            return (doctype, row.name) not in self.hidden
        return [Row({field: row.get(field) for field in fields})
            for row in self.data.get(doctype, {}).values() if match(row)]

    def rows(self, stations=None):
        return self.service['project'](self.profile, stations or ['WASH'], self.read)['WASH']

    def test_completed_operation_still_has_75_to_bundle_and_25_pending_receipt(self):
        # No active Process Execution is required; final submitted JC is authoritative.
        rows = self.rows()
        bundle = next(r for r in rows if r['name'] == 'bundle:WO')
        self.assertEqual((bundle['qty'], bundle['reported_qty'], bundle['received_qty'], bundle['pending_declared_qty']), (75, 100, 0, 25))
        self.assertEqual(next(r for r in rows if r['name'] == 'OUT')['qty'], 25)

    def test_partial_manufacture_and_cumulative_topup_are_counted_once(self):
        self.data['Work Order']['WO'].produced_qty = 25
        self.data['CFG Kanban Output Declaration']['OUT'].qty = 50
        self.declare('POSTED', 25, status='Posted')
        rows = self.rows()
        self.assertEqual(next(r for r in rows if r['name'] == 'bundle:WO')['qty'], 25)
        self.assertEqual(next(r for r in rows if r['name'] == 'OUT')['qty'], 50)
        self.assertFalse(any(r['name'] == 'POSTED' for r in rows))

    def test_other_station_declarations_reduce_the_shared_balance(self):
        self.declare('OTHER', 50, station='OTHER')
        rows = self.rows()
        self.assertEqual(next(r for r in rows if r['name'] == 'bundle:WO')['qty'], 25)
        self.assertFalse(any(r['name'] == 'OTHER' for r in rows))

    def test_posting_clears_receipt_and_history_without_losing_remaining_bundling(self):
        self.data['CFG Kanban Output Declaration']['OUT'].status = 'Posted'
        self.data['Work Order']['WO'].produced_qty = 25
        rows = self.rows()
        self.assertEqual([r['name'] for r in rows], ['bundle:WO'])
        self.assertEqual(rows[0]['qty'], 75)

    def test_receipt_draft_submitted_feedback_and_cancelled_are_distinct(self):
        declaration = self.data['CFG Kanban Output Declaration']['OUT']
        declaration.status = 'Bound to Draft'
        declaration.stock_entry = 'STE'
        entry = self.add('Stock Entry', 'STE', company='A', docstatus=0, purpose='Manufacture', work_order='WO')
        self.assertEqual(next(r for r in self.rows() if r['name'] == 'OUT')['status'], 'Manufacture Draft awaiting submission')
        entry.docstatus = 1
        row = next(r for r in self.rows() if r['name'] == 'OUT')
        self.assertEqual(row['status'], 'Receipt feedback pending')
        self.assertIn('do not post again', row['next_action'])
        entry.docstatus = 2
        self.assertEqual(next(r for r in self.rows() if r['name'] == 'OUT')['tone'], 'error')

    def test_disabled_master_does_not_hide_an_existing_unposted_declaration(self):
        self.data['CFG Kanban Master']['MASTER'].enable_station_output_declarations = 0
        self.assertEqual([r['name'] for r in self.rows()], ['OUT'])

    def test_dedicated_washing_station_can_differ_from_final_erp_job_station(self):
        self.data['Job Card']['FINAL'].workstation = 'PACK'
        self.assertEqual(next(r for r in self.rows() if r['name'] == 'bundle:WO')['qty'], 75)
        self.assertEqual(self.service['project'](self.profile, ['PACK'], self.read)['PACK'], [])

    def test_repeated_final_operation_requires_exact_job_operation_row(self):
        self.data['Work Order Operation']['OP-1'].operation = 'Washing'
        self.data['Job Card']['EARLY'].operation = 'Washing'
        self.assertEqual(next(r for r in self.rows() if r['name'] == 'bundle:WO')['qty'], 75)
        self.data['Job Card']['FINAL'].operation_id = None
        row = next(r for r in self.rows() if r['name'] == 'scope:WO')
        self.assertIsNone(row['qty'])
        self.assertEqual(row['tone'], 'error')

    def test_native_visibility_company_item_and_warehouse_scope_are_retained(self):
        self.hidden.add(('Work Order', 'WO'))
        self.assertEqual(self.rows(), [])
        self.hidden.clear()
        for field, value in [('company', 'B'), ('item_group', 'Other'), ('warehouse', 'OTHER')]:
            old = self.profile.get(field)
            self.profile[field] = value
            self.assertEqual(self.rows(), [])
            self.profile[field] = old
        self.data['Work Order']['WO'].company = 'B'
        self.assertEqual(self.rows(), [])

    def test_sales_filters_are_not_silently_ignored(self):
        self.profile.customer = 'CUSTOMER'
        self.assertEqual(self.rows(), [])
        self.data['CFG Kanban Cycle']['OWNER'].sales_order = 'SO'
        self.add('Sales Order', 'SO', customer='CUSTOMER', cfg_production_line='LINE')
        self.assertTrue(self.rows())
        self.profile.production_line = 'OTHER'
        self.assertEqual(self.rows(), [])

    def test_cancelled_declaration_restores_only_real_remaining_quantity(self):
        self.data['CFG Kanban Output Declaration']['OUT'].status = 'Cancelled'
        self.assertEqual(next(r for r in self.rows() if r['name'] == 'bundle:WO')['qty'], 100)
        self.data['Work Order']['WO'].produced_qty = 200
        self.assertFalse(any(r['name'].startswith('bundle:') for r in self.rows()))

    def test_read_only_and_opt_out_do_not_call_operational_services(self):
        before = json.dumps(self.data, sort_keys=True)
        self.rows()
        self.assertEqual(json.dumps(self.data, sort_keys=True), before)
        self.profile.show_output_followups = 0
        self.calls.clear()
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.calls, [])


if __name__ == '__main__':
    unittest.main()
