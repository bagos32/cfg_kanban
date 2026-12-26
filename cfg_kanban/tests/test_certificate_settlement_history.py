"""Execute the real scoped reader SQL in SQLite; native Bench acceptance is separate."""
import ast
import copy
from datetime import datetime
import importlib.util
import json
import sqlite3
import sys
import unittest
from unittest.mock import Mock, patch

from cfg_kanban.tests import test_certificate_deferred as fixtures

RUN = fixtures.RUN
OUTPUT = fixtures.OUTPUT
ROOT = fixtures.ROOT


class SettlementHistoryTests(unittest.TestCase):
    def setUp(self):
        self.h = fixtures.DeferredTests(methodName='runTest')
        self.h.setUp(); self.addCleanup(self.h.doCleanups)
        import cfg_kanban.services as services
        scope = patch.object(services, 'certificate_deferred', self.h.deferred, create=True)
        scope.start(); self.addCleanup(scope.stop)
        spec = importlib.util.spec_from_file_location('cfg_settlement_history_test', ROOT/'services/certificate_settlement_history.py')
        self.reader = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.reader)
        module = patch.dict(sys.modules, {'cfg_kanban.services.certificate_settlement_history': self.reader})
        module.start(); self.addCleanup(module.stop)
        self.db = sqlite3.connect(':memory:'); self.db.row_factory = sqlite3.Row; self.addCleanup(self.db.close)
        self.columns = {}
        for dt in (RUN, OUTPUT):
            slug = dt.lower().replace(' ', '_')
            meta = json.loads((ROOT/'cfg_kanban/doctype'/slug/(slug+'.json')).read_text())
            self.columns[dt] = ['name', 'creation', *[f['fieldname'] for f in meta['fields']]]
            self.db.execute('create table `tab'+dt+'` (' + ','.join('`'+f+'`' for f in self.columns[dt]) + ')')
        self.db.execute('create index history_order on `tabCFG Process Certificate Run` (kanban_card,deferred_settlement,physical_finished_on,name)')
        self.queries = []
        original = self.h.frappe.db.sql
        def sql(query, params=None, as_dict=False):
            if 'from `tabCFG Process Certificate Run` r where' in query:
                self.assertTrue(as_dict); self.queries.append((query, params))
                return [fixtures.Row(dict(row)) for row in self.db.execute(query.replace('%s', '?'), params)]
            return original(query, params, as_dict=as_dict)
        self.h.frappe.db.sql = sql

    def add(self, name, status='Awaiting ERP Settlement', finished='2026-12-26 12:00:00', **values):
        defaults = dict(status=status, settlement_state='Completed' if status == 'Completed' else
            'Cancelled' if status == 'Cancelled' else 'Queued', kanban_card='CARD', kanban_master='CERT',
            company='CO', deferred_settlement=1, physical_finished_on=finished, physical_finished_by='EMP',
            good_qty=10, stock_uom='Nos', kanban_cycle='CYCLE-'+name, repack_stock_entry=None)
        defaults.update(values)
        return self.h.add(RUN, name, **defaults)

    def sync(self):
        for dt, columns in self.columns.items():
            self.db.execute('delete from `tab'+dt+'`')
            rows = []
            for row in self.h.data[dt].values():
                values = []
                for name in columns:
                    value = row.get(name)
                    if isinstance(value, (list, dict)): value = json.dumps(value, default=str)
                    if isinstance(value, datetime): value = str(value)
                    values.append(value)
                rows.append(values)
            self.db.executemany('insert into `tab'+dt+'` values ('+','.join('?' for _ in columns)+')', rows)

    def page(self, **args):
        self.sync()
        return self.h.deferred.get_settlement_page('CARD', 'TOKEN', **args)

    def test_pending_is_default_and_history_contains_only_completed_cancelled(self):
        self.add('A'); self.add('B', status='Awaiting ERP Submission', repack_stock_entry='DRAFT', settlement_state='Draft Prepared')
        self.add('C', status='Completed'); self.add('D', status='Cancelled')
        self.add('E', settlement_state='Failed')
        pending = self.page(); history = self.page(view='History')
        self.assertEqual([r.name for r in pending['rows']], ['A', 'B', 'E'])
        self.assertEqual([r.name for r in history['rows']], ['D', 'C'])
        self.assertEqual(pending['total'], 3); self.assertEqual(history['total'], 2)
        self.assertTrue(pending['rows'][0].can_retry); self.assertFalse(pending['rows'][1].can_retry)
        self.assertTrue(all(not row.can_retry for row in history['rows']))
        allowed = set(self.reader.FIELDS) | {'can_retry'}
        self.assertTrue(all(set(row) <= allowed for row in pending['rows']+history['rows']))
        self.assertTrue(all('settlement_authorization_json' not in row for row in pending['rows']))
        self.assertEqual([r.name for r in self.h.deferred.get_settlements('CARD', 'TOKEN')], ['A', 'B', 'E'])

    def test_thousands_of_runs_have_no_eighty_or_twenty_record_cutoff(self):
        for i in range(1001):
            self.add('P-'+str(i).zfill(5)); self.add('H-'+str(i).zfill(5), status='Completed')
        before = copy.deepcopy(self.h.data)
        for view, reverse, prefix in (('Pending', False, 'P-'), ('History', True, 'H-')):
            cursor = None; names = []
            while True:
                start = len(self.queries)
                result = self.page(view=view, cursor=cursor, page_size=100)
                self.assertEqual(result['total'], 1001); self.assertLessEqual(len(result['rows']), 100)
                self.assertEqual(len(self.queries)-start, 2)
                self.assertEqual(self.queries[-1][1][-1], 101)
                names.extend(r.name for r in result['rows'])
                if not result['has_next']: break
                cursor = result['next_cursor']
            expected = sorted([prefix+str(i).zfill(5) for i in range(1001)], reverse=reverse)
            self.assertEqual(names, expected); self.assertEqual(len(set(names)), 1001)
        self.assertEqual(self.h.data, before)

    def test_keyset_paging_does_not_skip_pending_rows_after_earlier_rows_complete(self):
        for i in range(25): self.add('P-'+str(i).zfill(2))
        first = self.page(); self.assertEqual(len(first['rows']), 8)
        for row in first['rows'][:4]: self.h.frappe.get_doc(RUN, row.name).db_set('status', 'Completed')
        second = self.page(cursor=first['next_cursor'])
        self.assertEqual([r.name for r in second['rows']], ['P-'+str(i).zfill(2) for i in range(8,16)])
        self.assertEqual(second['total'], 21)

    def test_physical_finish_dates_are_inclusive_and_keep_microseconds(self):
        self.add('BEFORE', finished='2026-12-25 23:59:59.999999')
        self.add('FIRST', finished='2026-12-26 00:00:00')
        self.add('LAST', finished='2026-12-26 23:59:59.999999')
        self.add('AFTER', finished='2026-12-27 00:00:00')
        self.add('UNFINISHED', finished=None)
        result = self.page(from_date='2026-12-26', to_date='2026-12-26')
        self.assertEqual([r.name for r in result['rows']], ['FIRST', 'LAST'])
        self.assertEqual(self.page(to_date='2026-12-25')['total'], 1)
        self.assertEqual(self.page(from_date='2026-12-27')['total'], 1)

    def test_search_finds_run_cycle_repack_and_tag_without_duplicate_rows(self):
        self.add('PCRUN-123', kanban_cycle='CYCLE-XYZ', repack_stock_entry='MAT-STE-123')
        self.add('OTHER')
        for name in ('GROUP-1', 'GROUP-2'):
            self.h.add(OUTPUT, name, certificate_process_run='PCRUN-123', tag_code='103-25', status='ERP Posted')
        for value in ('PCRUN-123', 'CYCLE-XYZ', 'MAT-STE-123', '103-25'):
            result = self.page(search=value)
            self.assertEqual(result['total'], 1); self.assertEqual(result['rows'][0].name, 'PCRUN-123')

    def test_search_treats_wildcards_as_literal_and_parameters_cannot_change_scope(self):
        self.add('100%_MATCH'); self.add('100XYMATCH')
        self.assertEqual([r.name for r in self.page(search='%_')['rows']], ['100%_MATCH'])
        self.assertEqual(self.page(search="' or 1=1 --")['total'], 0)
        self.assertNotIn("' or 1=1", self.queries[-1][0])

    def test_company_card_master_and_employee_scope_cover_count_and_every_page(self):
        for i in range(12): self.add('OWN-'+str(i).zfill(2))
        self.add('OTHER-COMPANY', company='OTHER'); self.add('OTHER-CARD', kanban_card='OTHER')
        self.add('OTHER-MASTER', kanban_master='OTHER'); self.add('NOT-DEFERRED', deferred_settlement=0)
        self.add('OTHER-EMPLOYEE', physical_finished_by='OTHER')
        self.h.profile.kanban_role = 'Operator'
        result = self.page(); self.assertEqual(result['total'], 12)
        second = self.page(cursor=result['next_cursor']); self.assertEqual(second['total'], 12)
        self.assertEqual(len(second['rows']), 4); self.assertTrue(all(r.name.startswith('OWN-') for r in second['rows']))
        self.h.profile.employee = 'ANOTHER'
        with self.assertRaisesRegex(ValueError, 'page changed'): self.page(cursor=result['next_cursor'])
        self.assertEqual(self.page()['total'], 0)
        self.h.allowed_companies = ['OTHER']
        before = len(self.queries)
        with self.assertRaisesRegex(ValueError, 'Company'): self.page()
        self.assertEqual(len(self.queries), before)

    def test_cursor_cannot_be_reused_after_view_or_filter_changes(self):
        for i in range(12): self.add('P-'+str(i))
        cursor = self.page()['next_cursor']
        for args in (dict(view='History'), dict(search='P-'), dict(from_date='2026-12-26'), dict(page_size=10)):
            with self.subTest(args=args), self.assertRaisesRegex(ValueError, 'page changed'):
                self.page(cursor=cursor, **args)
        for bad in ('{', '[]', 'null', '{}', 'x'*1001):
            with self.subTest(cursor=bad), self.assertRaisesRegex(ValueError, 'page changed'):
                self.page(cursor=bad)

    def test_invalid_filters_and_unbounded_page_sizes_are_rejected_before_sql(self):
        for args in (dict(view='All'), dict(search='x'*101), dict(from_date='12/26/2026'), dict(to_date='2026-02-30'),
                     dict(from_date='2026-12-27', to_date='2026-12-26'), dict(page_size=0), dict(page_size=101),
                     dict(page_size='8.0'), dict(page_size=None), dict(page_size=True), dict(to_date='9999-12-31')):
            before = len(self.queries)
            with self.subTest(args=args), self.assertRaises(ValueError): self.page(**args)
            self.assertEqual(len(self.queries), before)

    def test_existing_migration_hook_registers_the_scoped_read_index(self):
        source = ast.parse((ROOT/'install.py').read_text())
        node = next(n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == '_ensure_certificate_settlement_indexes')
        scope = {'frappe': fixtures.Row(db=fixtures.Row(exists=lambda *_args: True,
            has_column=lambda *_args: True, add_index=Mock()))}
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'install.py', 'exec'), scope)
        scope['_ensure_certificate_settlement_indexes']()
        calls = scope['frappe'].db.add_index.call_args_list
        self.assertTrue(any(c.args == (RUN, ['kanban_card','deferred_settlement','status','physical_finished_on','name'],
                                      'cfg_certificate_card_status') for c in calls))
