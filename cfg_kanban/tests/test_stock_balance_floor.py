"""Actual Stock Balance provider/API over native-read and cache doubles; no ERP writes."""
import copy
import ast
import datetime as dt
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

from cfg_kanban.tests.test_network_display import Row, Cache, load

ROOT = Path(__file__).resolve().parents[1]
PROFILE = 'CFG Kanban Dashboard Profile'
FRAPPE_SOURCE = Path(os.environ.get('CFG_FRAPPE_SOURCE', ROOT.parent.parent / 'frappe' / 'frappe'))
MODEL_SOURCE = FRAPPE_SOURCE / 'model/__init__.py' if (FRAPPE_SOURCE / 'model/__init__.py').is_file() else FRAPPE_SOURCE / 'model_init.py'
META_SOURCE = FRAPPE_SOURCE / 'model/meta.py' if (FRAPPE_SOURCE / 'model/meta.py').is_file() else FRAPPE_SOURCE / 'meta.py'


class StockEnv:
    def __init__(self):
        self.seconds = 1000
        self.calls, self.raw_calls, self.writes = [], [], []
        self.hidden, self.denied_types, self.denied_fields = set(), set(), set()
        self.table_levels, self.meta_fields = [0], {}
        self.companies = {'OFFICE': {'A', 'B'}, 'LIMITED': {'A'}}
        self.data = {}
        self.f = Row(session=Row(user='OFFICE'), local=Row(site='test.local'), PermissionError=PermissionError,
            throw=self.throw, get_doc=self.doc, get_all=self.raw, get_list=self.native_list,
            get_roles=lambda: ['Stock User'], only_for=lambda roles: None,
            has_permission=self.has_permission, cache=Cache(lambda: self.seconds),
            db=Row(get_single_value=lambda *a: '6'),
            get_meta=self.meta)
        self.profile = self.add(PROFILE, 'STOCK', profile_name='Stock floor', active=1,
            view_type='Stock Balance', access_mode='Read Only', stock_item=None, stock_items=[],
            stock_company_abbreviations=0, item_group='Food',
            stock_companies=[Row(company='A', warehouse_scope='Selected Warehouses'), Row(company='B', warehouse_scope='Selected Warehouses')],
            stock_warehouses=[Row(company='A', warehouse='A1'), Row(company='A', warehouse='A2'), Row(company='B', warehouse='B1')],
            stock_page_rows=25, stock_max_items=500, stock_include_zero_items=1, stock_columns=[],
            stock_highlight_safety=1, refresh_interval_seconds=30,
            show_statistics=1, company=None, warehouse=None, customer=None, workstations=[])
        self.add('Company', 'A', abbr='MFG'); self.add('Company', 'B', abbr='SALE'); self.add('Company', 'C', abbr='OTHER')
        self.add('Item Group', 'Food', lft=1, rgt=4); self.add('Item Group', 'Food child', lft=2, rgt=3)
        self.add('Item Group', 'Other', lft=5, rgt=6)
        for name, company in [('A1', 'A'), ('A2', 'A'), ('A3', 'A'), ('B1', 'B'), ('C1', 'C')]:
            self.add('Warehouse', name, company=company, is_group=0, disabled=0, warehouse_type='')
        self.add('Warehouse', 'TRANSIT', company='A', is_group=0, disabled=0, warehouse_type='Transit')
        self.add('Warehouse', 'GROUP', company='A', is_group=1, disabled=0, warehouse_type='')
        self.add('Warehouse', 'DISABLED', company='A', is_group=0, disabled=1, warehouse_type='')
        for name, uom, group in [('FLV_WATER', 'Litre', 'Food'), ('TPJ', 'Bag', 'Food child'), ('UNTAGGED', 'Nos', 'Food'), ('ZERO', 'Nos', 'Food'), ('OTHER', 'Nos', 'Other')]:
            self.add('Item', name, item_name=name+' name', stock_uom=uom, item_group=group, is_stock_item=1, disabled=0,
                     safety_stock={'FLV_WATER':2500, 'TPJ':62, 'UNTAGGED':5}.get(name,0))
        self.add('Item', 'NONSTOCK', item_name='Operational supplies', stock_uom='Nos', item_group='Food', is_stock_item=0, disabled=0)
        for item, wh, qty in [('FLV_WATER','A1',1200), ('FLV_WATER','A2',600), ('FLV_WATER','B1',600),
                ('FLV_WATER','A3',5000), ('FLV_WATER','TRANSIT',300), ('FLV_WATER','C1',9000),
                ('TPJ','A1',50), ('TPJ','B1',12), ('UNTAGGED','B1',7)]:
            self.bin(item, wh, qty)
        ns = dict(frappe=self.f, Decimal=Decimal, InvalidOperation=InvalidOperation, hashlib=hashlib,
            json=json, math=math, time=Row(time=lambda: self.seconds),
            now_datetime=lambda: dt.datetime(2026,12,16,12)+dt.timedelta(seconds=self.seconds-1000),
            get_permitted_fields=self.fields, readable_rows=self.read)
        ns['lists'] = Row(**load('services/dashboard_lists.py', dict(frappe=self.f)))
        self.service = load('services/stock_balance_floor.py', ns)
        module = types.ModuleType('cfg_kanban.services.stock_balance_floor'); module.__dict__.update(self.service)
        self.modules = patch.dict(sys.modules, {module.__name__: module}); self.modules.start()
        self.api = load('api/dashboard.py', dict(frappe=self.f))

    def close(self):
        self.modules.stop()

    @staticmethod
    def throw(message, kind=ValueError):
        raise kind(message)

    def has_permission(self, doctype, *args, **kwargs):
        if doctype in self.denied_types:
            if kwargs.get('throw'):
                raise PermissionError('Denied')
            return False
        return True

    def add(self, doctype, name, **values):
        row = Row(doctype=doctype, name=name, **values)
        self.data.setdefault(doctype, {})[name] = row
        return row

    def bin(self, item, warehouse, qty, name=None):
        return self.add('Bin', name or item+'@'+warehouse, item_code=item, warehouse=warehouse,
                        stock_uom=self.data['Item'][item].stock_uom, actual_qty=qty)

    def doc(self, doctype, name, **kwargs):
        fixture = self
        class Doc(Row):
            def check_permission(doc, action):
                if (doctype, name) in fixture.hidden or doctype in fixture.denied_types:
                    raise PermissionError('Native document permission')
        return Doc(copy.deepcopy(self.data[doctype][name]))

    def meta(self, doctype):
        if doctype not in self.meta_fields:
            slug='_'.join(doctype.lower().split())
            path=ROOT/'cfg_kanban/doctype'/slug/(slug+'.json')
            self.meta_fields[doctype]={f['fieldname']:Row(f) for f in json.loads(path.read_text())['fields']} if path.is_file() else {}
        return Row(get_field=lambda name:self.meta_fields[doctype].get(name,Row(precision=None)),
                   get_permlevel_access=lambda **kwargs:self.table_levels)

    def fields(self, doctype, **kwargs):
        self.has_permission(doctype, throw=True)
        fields = {'name'}
        for row in self.data.get(doctype, {}).values():
            fields.update(row)
        extras = {'CFG Kanban Stock Company': ['company','warehouse_scope'],
                  'CFG Kanban Stock Warehouse': ['company','warehouse'],
                  'CFG Kanban Stock Item': ['item_code'],
                  'CFG Kanban Dashboard Column': ['column','enabled','width_weight','alignment','display_format']}
        fields.update(extras.get(doctype, []))
        # Like native Frappe, this database-field catalogue excludes the parent
        # Table containers. Their child values have a separate catalogue.
        if doctype == PROFILE:
            fields -= {'stock_companies','stock_warehouses','stock_columns','stock_items','workstations'}
        return [field for field in fields if (doctype, field) not in self.denied_fields]

    def fits(self, row, filters):
        for field, condition in (filters or {}).items():
            actual = row.get(field)
            if not isinstance(condition, (list, tuple)):
                if actual != condition: return False
            else:
                op, value = condition
                if op == 'in' and actual not in value: return False
                if op == '!=' and actual == value: return False
                if op == '>=' and not actual >= value: return False
                if op == '<=' and not actual <= value: return False
                if op == '>' and not str(actual) > str(value): return False
                if op == 'is' and (value != 'set' or actual in (None,'')): return False
                if op not in ('in','!=','>=','<=','>','is'): raise AssertionError(op)
        return True

    def raw(self, doctype, *, fields=None, filters=None, limit_page_length=0, **kwargs):
        self.raw_calls.append((doctype, fields, copy.deepcopy(filters)))
        if doctype == 'Bin':
            assert 'actual_qty' not in fields, 'Unrestricted queries may not read stock quantities'
        rows = [r for r in self.data.get(doctype, {}).values() if self.fits(r, filters)]
        rows = rows[:limit_page_length] if limit_page_length else rows
        return [Row({field: r.get(field) for field in fields}) for r in rows]

    def read(self, doctype, *, user, fields, filters, limit_page_length, **kwargs):
        self.calls.append((doctype, list(fields), copy.deepcopy(filters), user))
        self.has_permission(doctype, throw=True)
        rows = []
        for row in self.data.get(doctype, {}).values():
            if not self.fits(row, filters) or (doctype, row.name) in self.hidden: continue
            company = row.name if doctype == 'Company' else row.get('company')
            if company and company not in self.companies.get(user, set()): continue
            rows.append(Row({field: row.get(field) for field in fields}))
        return rows[:limit_page_length]

    def native_list(self, doctype, **kwargs):
        return self.read(doctype, user=self.f.session.user, **{k:v for k,v in kwargs.items() if k in ('fields','filters','limit_page_length')})

    def snapshot(self):
        return self.service['snapshot'](self.doc(PROFILE, self.profile.name), self.f.session.user)

    def detail(self, item='FLV_WATER', company='A', token=None):
        return self.api['get_stock_breakdown']('STOCK', item, company, token or self.snapshot()['snapshot_token'])


class StockBalanceTests(unittest.TestCase):
    def setUp(self):
        self.e = StockEnv(); self.addCleanup(self.e.close)

    def row(self, name='FLV_WATER', data=None):
        return next(r for r in (data or self.e.snapshot())['rows'] if r['item_code'] == name)

    def test_a01_company_columns_combined_and_same_snapshot_warehouse_sum(self):
        data = self.e.api['get_dashboard']('STOCK')
        row = self.row(data=data)
        self.assertEqual((row['company_0'],row['company_1'],row['combined_on_hand']), (1800,600,2400))
        detail = self.e.detail(token=data['snapshot_token'])
        self.assertEqual(detail['qty'], row['company_0'])
        self.assertEqual(sum(r['qty'] for r in detail['warehouses']), detail['qty'])
        self.assertEqual([r['warehouse'] for r in detail['warehouses']], ['A1','A2'])
        self.assertEqual([c['label'] for c in data['columns']], ['Item','Item Name','Stock UOM','A','B','Combined On Hand','Safety Stock'])

    def test_a02_untagged_items_appear_and_tags_certificates_never_multiply_erp_stock(self):
        for i in range(20):
            self.e.add('CFG Kanban Handling Unit', str(i), item_code='FLV_WATER', current_qty=1200, process_certificate_set=str(i))
        self.assertEqual(self.row()['combined_on_hand'], 2400)
        self.assertEqual(self.row('UNTAGGED')['combined_on_hand'], 7)
        self.assertFalse(any(c[0] in ('CFG Kanban Handling Unit','Batch','CFG Process Certificate Set') for c in self.e.calls+self.e.raw_calls))

    def test_a03_exact_scope_uom_negative_fractional_and_authorized_zero(self):
        data = self.e.snapshot()
        self.assertEqual((self.row('TPJ', data)['combined_on_hand'],self.row('TPJ',data)['stock_uom']), (62,'Bag'))
        self.assertEqual(self.row('ZERO', data)['company_0'], 0)
        self.e.data['Bin']['FLV_WATER@A1'].actual_qty = -3.123456
        self.e.seconds += 31
        self.assertEqual(self.row()['company_0'], 596.876544)
        self.assertEqual(self.row()['combined_on_hand'], 1196.876544)

    def test_explicit_all_warehouse_choice_excludes_transit_group_and_disabled(self):
        self.e.profile.stock_companies[0].warehouse_scope = 'All Eligible Warehouses'
        self.e.profile.stock_warehouses = [Row(company='B',warehouse='B1')]
        self.assertEqual(self.row()['company_0'], 6800)
        self.assertEqual([r['warehouse'] for r in self.e.detail()['warehouses']], ['A1','A2','A3'])

    def test_a04_only_bin_posting_changes_quantity_draft_receipts_and_wip_do_not_count(self):
        for doctype in ('Purchase Receipt','Stock Entry','CFG Kanban Production Resource','CFG Kanban Output Declaration'):
            self.e.add(doctype,'DRAFT',qty=10000,docstatus=0)
        self.assertEqual(self.row()['combined_on_hand'], 2400)
        self.e.data['Bin']['FLV_WATER@B1'].actual_qty += 100
        self.e.seconds += 31
        self.assertEqual(self.row()['company_1'], 700)

    def test_a05_incomplete_company_warehouse_or_bin_scope_is_rejected(self):
        for hidden in [('Company','B'),('Warehouse','A2'),('Bin','FLV_WATER@A2')]:
            with self.subTest(hidden=hidden):
                self.e.hidden.add(hidden)
                with self.assertRaises(PermissionError): self.e.snapshot()
                self.e.hidden.clear()

    def test_limited_native_company_user_is_denied_combined_scope(self):
        self.e.f.session.user = 'LIMITED'
        with self.assertRaises(PermissionError): self.e.snapshot()

    def test_item_restrictions_filter_rows_and_an_exact_denied_item_errors(self):
        self.e.hidden.add(('Item','FLV_WATER'))
        self.assertNotIn('FLV_WATER', [r['item_code'] for r in self.e.snapshot()['rows']])
        self.e.profile.stock_item = 'FLV_WATER'
        with self.assertRaises(PermissionError): self.e.snapshot()

    def test_permission_and_field_revocation_reject_cached_quantity_and_drilldown(self):
        data = self.e.snapshot()
        for target in [('Bin','actual_qty'),('Warehouse','warehouse_type'),(PROFILE,'stock_company_abbreviations')]:
            with self.subTest(target=target):
                self.e.denied_fields.add(target)
                with self.assertRaises(PermissionError): self.e.detail(token=data['snapshot_token'])
                self.e.denied_fields.clear()
        self.e.hidden.add(('Bin','FLV_WATER@A1'))
        with self.assertRaises(PermissionError): self.e.snapshot()

    def test_every_required_doctype_read_is_checked(self):
        for doctype in ('Bin','Item','Warehouse','Company',PROFILE,'CFG Kanban Stock Company','CFG Kanban Stock Warehouse','CFG Kanban Stock Item','CFG Kanban Dashboard Column','Item Group'):
            with self.subTest(doctype=doctype):
                self.e.denied_types.add(doctype)
                with self.assertRaises(PermissionError): self.e.snapshot()
                self.e.denied_types.clear()

    def test_newly_hidden_warehouse_in_all_scope_rejects_cache_hit(self):
        self.e.profile.stock_companies[0].warehouse_scope='All Eligible Warehouses'
        self.e.profile.stock_warehouses=[Row(company='B',warehouse='B1')]
        self.e.snapshot()
        self.e.add('Warehouse','NEW',company='A',is_group=0,disabled=0,warehouse_type='')
        self.e.hidden.add(('Warehouse','NEW'))
        with self.assertRaises(PermissionError): self.e.snapshot()

    def test_cache_membership_changes_rebuild_and_item_name_order_stays_stable(self):
        first = self.e.snapshot()
        second = self.e.snapshot()
        self.assertEqual(first['snapshot_token'], second['snapshot_token'])
        self.assertEqual(sum(c[0]=='Bin' and 'actual_qty' in c[1] for c in self.e.calls),1)
        self.e.bin('ZERO','A1',9)
        third = self.e.snapshot()
        self.assertNotEqual(first['snapshot_token'],third['snapshot_token'])
        self.assertEqual(self.row('ZERO',third)['combined_on_hand'],9)
        self.assertEqual([r['item_code'] for r in third['rows']], sorted(r['item_code'] for r in third['rows']))

    def test_a06_company_order_and_scope_changes_reject_stale_drill_token(self):
        old = self.e.snapshot()
        self.e.profile.stock_companies.reverse()
        current = self.e.snapshot()
        self.assertEqual(self.row(data=current)['company_0'],600)
        with self.assertRaisesRegex(ValueError,'changed or expired'):
            self.e.detail(token=old['snapshot_token'])

    def test_expired_snapshot_cannot_show_a_different_warehouse_sum_under_old_cell(self):
        old=self.e.snapshot()
        self.e.data['Bin']['FLV_WATER@A1'].actual_qty=100
        self.e.seconds += 31
        with self.assertRaisesRegex(ValueError,'changed or expired'):
            self.e.detail(token=old['snapshot_token'])

    def test_direct_api_rejects_other_company_item_profile_and_client_selected_warehouses(self):
        token=self.e.snapshot()['snapshot_token']
        for item,company in [('FLV_WATER','C'),('OTHER','A'),('NONSTOCK','A')]:
            with self.assertRaises(PermissionError): self.e.detail(item,company,token)
        self.e.hidden.add((PROFILE,'STOCK'))
        with self.assertRaises(PermissionError): self.e.api['get_stock_breakdown']('STOCK','FLV_WATER','A',token)
        self.e.hidden.clear(); self.e.profile.active=0
        with self.assertRaises(PermissionError): self.e.api['get_stock_breakdown']('STOCK','FLV_WATER','A',token)

    def test_guest_and_delegated_user_cannot_use_desk_provider(self):
        for user in ('Guest','LIMITED'):
            with self.assertRaises(PermissionError): self.e.service['snapshot'](self.e.profile,user)

    def test_configuration_rejects_duplicate_unknown_foreign_transit_group_and_disabled_warehouses(self):
        for warehouse in ('B1','C1','TRANSIT','GROUP','DISABLED','MISSING'):
            with self.subTest(warehouse=warehouse):
                old=copy.deepcopy(self.e.profile.stock_warehouses)
                self.e.profile.stock_warehouses[0].warehouse=warehouse
                with self.assertRaises(ValueError): self.e.service['validate_configuration'](self.e.profile)
                self.e.profile.stock_warehouses=old
        self.e.profile.stock_companies.append(Row(company='A',warehouse_scope='All Eligible Warehouses'))
        with self.assertRaises(ValueError): self.e.snapshot()

    def test_configuration_requires_explicit_scope_and_read_only(self):
        for field,value in [('stock_companies',[]),('stock_warehouses',[]),('access_mode','Supervisor'),
                ('stock_page_rows',0),('stock_max_items',0),('refresh_interval_seconds',1)]:
            with self.subTest(field=field):
                old=self.e.profile.get(field);self.e.profile[field]=value
                with self.assertRaises(ValueError): self.e.snapshot()
                self.e.profile[field]=old
        self.e.profile.stock_companies[0].warehouse_scope='All Eligible Warehouses'
        with self.assertRaises(ValueError): self.e.snapshot()

    def test_item_group_descendants_and_practical_item_limit(self):
        self.assertIn('TPJ',[r['item_code'] for r in self.e.snapshot()['rows']])
        self.e.profile.stock_max_items=1
        with self.assertRaisesRegex(ValueError,'scope is too large'): self.e.snapshot()
        self.e.profile.stock_item='FLV_WATER'
        self.assertEqual(len(self.e.snapshot()['rows']),1)

    def test_optional_nonstock_source_is_deferred_and_exact_nonstock_configuration_refused(self):
        self.assertNotIn('NONSTOCK',[r['item_code'] for r in self.e.snapshot()['rows']])
        self.e.profile.stock_item='NONSTOCK'
        with self.assertRaisesRegex(ValueError,'ERP stock Items only'):
            self.e.service['validate_configuration'](self.e.profile)

    def test_inconsistent_uom_duplicate_bin_nonfinite_and_future_postings_are_unavailable(self):
        row=self.e.data['Bin']['FLV_WATER@A1']
        for field,value in [('stock_uom','Kg'),('actual_qty',float('nan')),('actual_qty',float('inf'))]:
            with self.subTest(field=field,value=value):
                old=row[field]; row[field]=value
                with self.assertRaisesRegex(ValueError,'Stock data unavailable'): self.e.snapshot()
                row[field]=old
        self.e.add('Stock Ledger Entry','FUTURE',item_code='FLV_WATER',warehouse='A1',posting_date='2026-12-17',is_cancelled=0)
        with self.assertRaisesRegex(ValueError,'future-dated'): self.e.snapshot()
        self.e.data['Stock Ledger Entry']['FUTURE'].is_cancelled=1
        self.assertEqual(self.row()['combined_on_hand'],2400)

    def test_duplicate_bin_rows_cannot_double_count(self):
        self.e.bin('FLV_WATER','A1',1200,name='DUPLICATE')
        with self.assertRaisesRegex(ValueError,'inconsistent ERP'): self.e.snapshot()

    def test_zero_hide_preserves_cancelling_positive_negative_positions(self):
        self.e.profile.stock_include_zero_items=0
        self.assertNotIn('ZERO',[r['item_code'] for r in self.e.snapshot()['rows']])
        self.e.bin('ZERO','A1',5); self.e.bin('ZERO','A2',-5)
        self.assertEqual(self.row('ZERO')['combined_on_hand'],0)

    def test_stock_source_queries_are_batched_and_no_mutation_or_prices_are_returned(self):
        before=copy.deepcopy(self.e.data)
        data=self.e.snapshot()
        serialized=json.dumps(data)
        for word in ('valuation_rate','stock_value','supplier','salary','price_list'):
            self.assertNotIn(word,serialized)
        self.assertEqual(before,self.e.data)
        self.assertEqual(sum(c[0]=='Bin' for c in self.e.calls),2)
        self.assertEqual(sum(c[0]=='Warehouse' for c in self.e.calls),1)

    def test_safety_stock_once_per_item_against_combined_not_each_company(self):
        data=self.e.snapshot()
        water=self.row(data=data)
        self.assertEqual((water['combined_on_hand'], water['safety_stock'], water['below_safety']), (2400,2500,True))
        self.assertFalse(self.row('TPJ',data)['below_safety'], 'At threshold is not below')
        self.assertFalse(self.row('UNTAGGED',data)['below_safety'], 'Combined exceeds threshold')
        self.assertEqual(data['statistics']['below_safety'],1)
        self.assertEqual(len([c for c in data['columns'] if c['key']=='safety_stock']),1)
        self.assertEqual(self.e.data['Item']['FLV_WATER'].safety_stock,2500,'Read-only; never update the Item')

    def test_blank_zero_and_negative_stock_safety_comparison(self):
        for value in (None,0):
            self.e.data['Item']['FLV_WATER'].safety_stock=value
            row=self.row()
            self.assertEqual(row['safety_stock'],0)
            self.assertFalse(row['below_safety'])
        self.e.data['Item']['FLV_WATER'].safety_stock=1
        self.e.data['Bin']['FLV_WATER@A1'].actual_qty=-5000
        self.e.seconds+=31
        self.assertTrue(self.row()['below_safety'])

    def test_invalid_safety_stock_is_unavailable_not_a_false_zero(self):
        for value in (-1,'bad',float('inf'),float('nan')):
            with self.subTest(value=value):
                self.e.data['Item']['FLV_WATER'].safety_stock=value
                with self.assertRaisesRegex(ValueError,'Stock data unavailable'):self.e.snapshot()

    def test_safety_change_invalidates_cached_snapshot_and_drill_token(self):
        old=self.e.snapshot()
        self.e.data['Item']['FLV_WATER'].safety_stock=2300
        current=self.e.snapshot()
        self.assertNotEqual(old['snapshot_token'], current['snapshot_token'])
        self.assertFalse(self.row(data=current)['below_safety'])
        with self.assertRaisesRegex(ValueError,'changed or expired'):self.e.detail(token=old['snapshot_token'])

    def test_safety_read_is_required_when_shown_or_highlighted_and_revoked_on_cache_hit(self):
        self.e.snapshot()
        self.e.denied_fields.add(('Item','safety_stock'))
        with self.assertRaises(PermissionError):self.e.snapshot()
        self.e.profile.stock_columns=[Row(column='Item',enabled=1)]
        with self.assertRaises(PermissionError):self.e.snapshot()
        self.e.profile.stock_highlight_safety=0
        data=self.e.snapshot()
        self.assertNotIn('safety_stock',self.row(data=data))
        self.assertNotIn('below_safety',data['statistics'])
        self.assertFalse(any('safety_stock' in c[1] for c in self.e.calls[-4:] if c[0]=='Item'))

    def test_select_and_order_columns_company_group_width_and_formats(self):
        self.e.profile.stock_columns=[Row(column=label,enabled=1,width_weight=weight,alignment=align,display_format=style)
            for label,weight,align,style in [('Safety Stock',10,'Right','Whole Number'),('Item Name',20,'Left','Auto'),
                ('Company Balances',40,'Right','One Decimal'),('Stock UOM',10,'Center','Auto'),('Combined On Hand',20,'Right','Auto')]]
        data=self.e.snapshot()
        self.assertEqual([c['label'] for c in data['columns']],['Safety Stock','Item Name','A','B','Stock UOM','Combined On Hand'])
        self.assertEqual([c['weight'] for c in data['columns'] if c.get('company')],[20,20])
        self.assertEqual(data['columns'][0]['display_format'],'Whole Number')
        self.assertEqual(data['columns'][4]['alignment'],'center')
        self.assertEqual(self.e.detail(token=data['snapshot_token'])['qty'],self.row(data=data)['company_0'])

    def test_hidden_columns_keep_calculation_and_arbitrary_fields_are_rejected(self):
        self.e.profile.stock_columns=[Row(column='Item',enabled=1),Row(column='Combined On Hand',enabled=1),Row(column='Safety Stock',enabled=0)]
        data=self.e.snapshot()
        self.assertEqual([c['label'] for c in data['columns']],['Item','Combined On Hand'])
        self.assertEqual(self.row(data=data)['combined_on_hand'],2400)
        for bad in ['valuation_rate','salary','*']:
            self.e.profile.stock_columns=[Row(column=bad,enabled=1)]
            with self.assertRaises(ValueError):self.e.snapshot()
        self.e.profile.stock_columns=[Row(column='Item',enabled=1),Row(column='Item',enabled=0)]
        with self.assertRaises(ValueError):self.e.snapshot()

    def test_column_catalogue_exposes_only_approved_keys_and_defaults(self):
        result=self.e.api['get_view_columns']('Stock Balance')
        self.assertEqual([r['label'] for r in result['columns']],['Item','Item Name','Stock UOM','Company Balances','Combined On Hand','Safety Stock'])
        self.assertEqual([r[0] for r in result['defaults']],list(self.e.service['COLUMNS']))

    def test_dense_empty_item_warehouse_detail_scope_is_bounded(self):
        self.e.profile.stock_companies[0].warehouse_scope='All Eligible Warehouses'
        self.e.profile.stock_warehouses=[Row(company='B',warehouse='B1')]
        for i in range(200):
            self.e.add('Warehouse','W'+str(i),company='A',is_group=0,disabled=0,warehouse_type='')
            self.e.add('Item','I'+str(i),item_name='Item',stock_uom='Nos',item_group='Food',is_stock_item=1,disabled=0,safety_stock=0)
        # 204 * 204 is valid, then 250 * 204 exceeds 50k even with few Bins.
        self.e.snapshot()
        for i in range(46):
            self.e.add('Item','X'+str(i),item_name='Item',stock_uom='Nos',item_group='Food',is_stock_item=1,disabled=0,safety_stock=0)
        with self.assertRaisesRegex(ValueError,'scope is too large'):self.e.snapshot()

    def test_empty_visible_item_scope_is_empty_without_bin_queries(self):
        for item in self.e.data['Item']:self.e.hidden.add(('Item',item))
        data=self.e.snapshot()
        self.assertEqual(data['rows'],[])
        self.assertFalse(any(c[0]=='Bin' for c in self.e.calls+self.e.raw_calls))

    def test_native_zero_quantity_precision_is_preserved(self):
        original=self.e.f.get_meta
        self.e.f.get_meta=lambda doctype:Row(get_field=lambda name:Row(precision='0')) if doctype=='Bin' else original(doctype)
        self.assertEqual(next(c for c in self.e.snapshot()['columns'] if c.get('company'))['precision'],0)
        self.assertEqual(self.e.detail()['quantity_precision'],0)

    def test_stock_role_can_list_new_view_without_manufacturing_role(self):
        self.assertEqual(self.e.api['get_profiles']()[0].name,'STOCK')
        self.e.denied_types.add('Bin')
        self.assertEqual(self.e.api['get_profiles'](),[])

    def test_dashboard_profile_validate_uses_saved_stock_configuration(self):
        class Document: pass
        ns=load('cfg_kanban/doctype/cfg_kanban_dashboard_profile/cfg_kanban_dashboard_profile.py',dict(frappe=self.e.f,Document=Document,cint=int))
        validate=ns['CFGKanbanDashboardProfile'].validate
        validate(self.e.profile)
        self.e.profile.access_mode='Supervisor'
        with self.assertRaisesRegex(ValueError,'read-only'):validate(self.e.profile)

    def test_stock_profile_cannot_be_used_by_a_paired_tv_with_single_company_approval(self):
        from cfg_kanban.tests.test_network_display import Env
        e=Env();self.addCleanup(e.close)
        e.profile.view_type='Stock Balance'
        with self.assertRaises(PermissionError):e.net['profile_scope'](e.profile.name,'A','OFFICE')

    def test_table_container_permlevel_revocation_blocks_cached_snapshot_and_details(self):
        for name in ('stock_companies','stock_warehouses','stock_columns','stock_items'):
            with self.subTest(field=name):
                old=self.e.snapshot()
                field=self.e.meta(PROFILE).get_field(name)
                field.permlevel=1
                with self.assertRaises(PermissionError):self.e.snapshot()
                with self.assertRaises(PermissionError):self.e.detail(token=old['snapshot_token'])
                self.e.table_levels=[0,1]
                self.assertEqual(self.row()['combined_on_hand'],2400)
                field.permlevel=0;self.e.table_levels=[0]

    def test_missing_or_changed_profile_table_metadata_is_refused(self):
        for name in ('stock_companies','stock_warehouses','stock_columns','stock_items'):
            for field,value in [('fieldtype','Data'),('options','Other Table')]:
                with self.subTest(table=name,field=field):
                    metadata=self.e.meta(PROFILE).get_field(name)
                    old=metadata[field];metadata[field]=value
                    with self.assertRaises(PermissionError):self.e.snapshot()
                    metadata[field]=old

    def test_multiple_selected_items_filter_before_totals_safety_and_warehouse_details(self):
        self.e.profile.stock_items=[Row(item_code='TPJ'),Row(item_code='FLV_WATER')]
        data=self.e.snapshot()
        self.assertEqual([r['item_code'] for r in data['rows']],['FLV_WATER','TPJ'])
        self.assertEqual(data['statistics']['items'],2)
        self.assertEqual(self.row(data=data)['combined_on_hand'],2400)
        self.assertEqual(self.row('TPJ',data)['combined_on_hand'],62)
        self.assertEqual(data['statistics']['below_safety'],1)
        self.assertEqual(self.e.detail(token=data['snapshot_token'])['qty'],1800)
        with self.assertRaises(PermissionError):self.e.detail('UNTAGGED','B',data['snapshot_token'])
        for doctype,fields,filters,user in self.e.calls:
            if doctype=='Bin':self.assertEqual(set(filters['item_code'][1]),{'TPJ','FLV_WATER'})

    def test_selection_edit_invalidates_old_details_and_clearing_selects_all(self):
        self.e.profile.stock_items=[Row(item_code='FLV_WATER'),Row(item_code='TPJ')]
        old=self.e.snapshot()
        self.e.profile.stock_items=[Row(item_code='FLV_WATER')]
        with self.assertRaisesRegex(ValueError,'changed or expired'):self.e.detail(token=old['snapshot_token'])
        self.e.profile.stock_items=[]
        self.assertEqual(len(self.e.snapshot()['rows']),4)

    def test_selected_items_and_item_group_intersection_never_return_a_partial_selection(self):
        self.e.profile.stock_items=[Row(item_code='FLV_WATER'),Row(item_code='OTHER')]
        with self.assertRaisesRegex(ValueError,'clear Item Group'):
            self.e.service['validate_configuration'](self.e.profile)
        with self.assertRaises(PermissionError):self.e.snapshot()
        self.e.profile.item_group=None
        self.e.service['validate_configuration'](self.e.profile)
        self.assertEqual([r['item_code'] for r in self.e.snapshot()['rows']],['FLV_WATER','OTHER'])

    def test_missing_inactive_nonstock_duplicate_blank_and_oversize_selections_are_rejected(self):
        for name in ('NONSTOCK','MISSING'):
            self.e.profile.stock_items=[Row(item_code='FLV_WATER'),Row(item_code=name)]
            with self.assertRaisesRegex(ValueError,'ERP stock Items only'):self.e.service['validate_configuration'](self.e.profile)
        self.e.profile.stock_items=[Row(item_code='FLV_WATER'),Row(item_code='TPJ')]
        self.e.data['Item']['TPJ'].disabled=1
        with self.assertRaises(ValueError):self.e.service['validate_configuration'](self.e.profile)
        self.e.data['Item']['TPJ'].disabled=0
        for rows in [[Row(item_code='TPJ'),Row(item_code='TPJ')],[Row(item_code='')]]:
            self.e.profile.stock_items=rows
            with self.assertRaisesRegex(ValueError,'distinct Items'):self.e.snapshot()
        self.e.profile.stock_items=[Row(item_code='FLV_WATER'),Row(item_code='TPJ')];self.e.profile.stock_max_items=1
        with self.assertRaisesRegex(ValueError,'scope is too large'):self.e.snapshot()

    def test_explicit_hidden_item_and_revoked_child_field_reject_cached_selection(self):
        self.e.profile.stock_items=[Row(item_code='FLV_WATER'),Row(item_code='TPJ')]
        old=self.e.snapshot()
        self.e.hidden.add(('Item','TPJ'))
        with self.assertRaises(PermissionError):self.e.snapshot()
        self.e.hidden.clear();self.e.denied_fields.add(('CFG Kanban Stock Item','item_code'))
        with self.assertRaises(PermissionError):self.e.detail(token=old['snapshot_token'])

    def test_legacy_single_item_fallback_and_new_selection_precedence(self):
        self.e.profile.stock_item='FLV_WATER'
        self.assertEqual([r['item_code'] for r in self.e.snapshot()['rows']],['FLV_WATER'])
        self.e.profile.stock_items=[Row(item_code='TPJ')]
        self.assertEqual([r['item_code'] for r in self.e.snapshot()['rows']],['TPJ'])

    def test_company_abbreviations_change_headers_without_changing_company_scope(self):
        old=self.e.snapshot()
        self.assertEqual([c['label'] for c in old['columns'] if c.get('company')],['A','B'])
        self.e.profile.stock_company_abbreviations=1
        data=self.e.snapshot()
        self.assertEqual([c['label'] for c in data['columns'] if c.get('company')],['MFG','SALE'])
        self.assertEqual([c['company'] for c in data['columns'] if c.get('company')],['A','B'])
        self.assertEqual(self.row(data=data)['combined_on_hand'],2400)
        self.assertEqual(self.e.detail(company='A',token=data['snapshot_token'])['company'],'A')
        with self.assertRaises(PermissionError):self.e.detail(company='MFG',token=data['snapshot_token'])
        self.e.hidden.add(('Company','B'))
        with self.assertRaises(PermissionError):self.e.snapshot()

    def test_missing_and_duplicate_abbreviations_remain_unambiguous(self):
        self.e.profile.stock_company_abbreviations=1
        self.e.data['Company']['A'].abbr=''
        self.assertEqual(next(c for c in self.e.snapshot()['columns'] if c.get('company')=='A')['label'],'A')
        self.e.data['Company']['A'].abbr='SAME';self.e.data['Company']['B'].abbr='SAME'
        self.assertEqual([c['label'] for c in self.e.snapshot()['columns'] if c.get('company')],['SAME (A)','SAME (B)'])

    def test_abbreviation_read_is_only_required_when_enabled_and_rechecked_on_cache_hit(self):
        self.e.denied_fields.add(('Company','abbr'))
        self.e.snapshot()
        self.e.profile.stock_company_abbreviations=1
        with self.assertRaises(PermissionError):self.e.snapshot()
        self.e.denied_fields.clear();self.e.snapshot();self.e.denied_fields.add(('Company','abbr'))
        with self.assertRaises(PermissionError):self.e.snapshot()


@unittest.skipUnless(MODEL_SOURCE.is_file() and META_SOURCE.is_file(), 'Provide CFG_FRAPPE_SOURCE for native v15 field-permission regression')
class NativeStockFieldPermissionTests(unittest.TestCase):
    """Execute the actual v15 field catalogue and Meta permission methods.

    SQL/metadata storage are adapters; native Table exclusion and role-level
    calculation are not replaced. No ERP database or permission bypass is used.
    """
    def setUp(self):
        self.e=StockEnv();self.addCleanup(self.e.close)
        source=ast.parse(MODEL_SOURCE.read_text())
        constants={'data_fieldtypes','no_value_fields','NO_VALUE_FIELDS','default_fields','DEFAULT_FIELDS',
                   'optional_fields','child_table_fields','core_doctypes_list','CORE_DOCTYPES'}
        nodes=[node for node in source.body if (isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id in constants for t in node.targets))
               or (isinstance(node,ast.FunctionDef) and node.name=='get_permitted_fields')]
        namespace={'frappe':self.e.f}
        exec(compile(ast.Module(body=nodes,type_ignores=[]),str(MODEL_SOURCE),'exec'),namespace)
        meta_source=ast.parse(META_SOURCE.read_text())
        native=next(node for node in meta_source.body if isinstance(node,ast.ClassDef) and node.name=='Meta')
        methods={'get_valid_columns','get_permitted_fieldnames','get_fieldnames_with_value','get_permlevel_access','get_permissions'}
        native.bases=[];native.decorator_list=[]
        native.body=[node for node in native.body if isinstance(node,ast.FunctionDef) and node.name in methods]
        exec(compile(ast.Module(body=[native],type_ignores=[]),str(META_SOURCE),'exec'),namespace)
        NativeMeta=namespace['Meta'];self.metas={}
        def meta(doctype):
            if doctype not in self.metas:
                obj=NativeMeta();obj.name=doctype
                slug='_'.join(doctype.lower().split());path=ROOT/'cfg_kanban/doctype'/slug/(slug+'.json')
                if path.is_file():
                    record=json.loads(path.read_text())
                    obj.fields=[Row(permlevel=field.get('permlevel') or 0,is_virtual=field.get('is_virtual') or 0,
                                    **{k:v for k,v in field.items() if k not in ('permlevel','is_virtual')}) for field in record['fields']]
                    obj.permissions=[Row(permlevel=row.get('permlevel') or 0,**{k:v for k,v in row.items() if k!='permlevel'}) for row in record.get('permissions',[])]
                    obj.istable=record.get('istable',0)
                else:
                    names=set().union(*(set(row) for row in self.e.data.get(doctype,{}).values()))-set(namespace['default_fields'])
                    obj.fields=[Row(fieldname=name,fieldtype='Data',permlevel=0,is_virtual=0,precision=None) for name in names]
                    obj.permissions=[Row(role='Stock User',read=1,permlevel=0)];obj.istable=0
                obj.special_doctypes=[];obj.default_fields=list(namespace['default_fields'])
                obj.get=lambda key,default=None:getattr(obj,key,default)
                obj.get_field=lambda name:next((f for f in obj.fields if f.fieldname==name),None)
                self.metas[doctype]=obj
            return self.metas[doctype]
        self.e.f.db.table_exists=lambda name:False
        self.e.f.get_meta=meta
        self.e.f.get_roles=lambda user=None:['Stock User','System Manager'] if user=='Administrator' else ['Stock User']
        self.e.f.share=Row(get_shared=lambda *args,**kwargs:[])
        self.native_fields=namespace['get_permitted_fields']
        self.e.service['get_permitted_fields']=self.native_fields

    def test_administrator_can_read_stock_profile_when_native_catalogue_excludes_table_containers(self):
        self.e.f.session.user='Administrator';self.e.companies['Administrator']={'A','B'}
        allowed=set(self.native_fields(PROFILE,user='Administrator',permission_type='read',ignore_virtual=True))
        self.assertTrue({'stock_companies','stock_warehouses','stock_columns','stock_items'}.isdisjoint(allowed))
        self.e.profile.stock_items=[Row(item_code='FLV_WATER'),Row(item_code='TPJ')]
        self.e.profile.stock_company_abbreviations=1
        data=self.e.api['get_dashboard']('STOCK')
        self.assertEqual(data['rows'][0]['combined_on_hand'],2400)
        self.assertEqual(self.e.detail(token=data['snapshot_token'])['qty'],1800)

    def test_nonadmin_reader_keeps_native_scalar_child_and_table_permission_levels(self):
        data=self.e.snapshot()
        self.assertEqual(data['rows'][0]['combined_on_hand'],2400)
        meta=self.e.f.get_meta(PROFILE)
        for name in ('stock_companies','stock_warehouses','stock_columns','stock_items','stock_company_abbreviations'):
            with self.subTest(field=name):
                field=meta.get_field(name);field.permlevel=1
                with self.assertRaises(PermissionError):self.e.detail(token=data['snapshot_token'])
                field.permlevel=0
        child=self.e.f.get_meta('CFG Kanban Stock Warehouse').get_field('warehouse')
        child.permlevel=1
        with self.assertRaises(PermissionError):self.e.snapshot()
        child.permlevel=0
        self.assertEqual(self.e.snapshot()['rows'][0]['combined_on_hand'],2400)

    def test_native_explicit_higher_level_grant_allows_parent_table_and_child_fields(self):
        meta=self.e.f.get_meta(PROFILE)
        meta.permissions.append(Row(role='Stock User',read=1,permlevel=1))
        for name in ('stock_companies','stock_warehouses','stock_columns','stock_items'):
            meta.get_field(name).permlevel=1
        self.e.f.get_meta('CFG Kanban Stock Warehouse').get_field('warehouse').permlevel=1
        data=self.e.snapshot()
        self.assertEqual(data['rows'][0]['combined_on_hand'],2400)
        self.assertEqual(self.e.detail(token=data['snapshot_token'])['qty'],1800)


class StockItemMigrationTests(unittest.TestCase):
    def setUp(self):
        self.e=StockEnv();self.addCleanup(self.e.close)
        self.e.profile.stock_item='FLV_WATER'
        self.writes=[];self.cleared=[];self.fail_insert=False
        fixture=self
        class Profile(Row):
            def append(doc,field,values):
                assert field=='stock_items'
                class Child(Row):
                    def insert(child,**kwargs):
                        assert kwargs=={'ignore_permissions':True}
                        if fixture.fail_insert:raise ValueError('Insert failed')
                        fixture.e.data[PROFILE][doc.name].stock_items.append(Row(child))
                        return child
                return Child(values)
        def get_doc(doctype,name,**kwargs):
            self.assertEqual((doctype,kwargs),(PROFILE,{'for_update':True}))
            return Profile(copy.deepcopy(self.e.data[doctype][name]))
        def set_value(doctype,name,field,value,**kwargs):
            self.assertEqual((doctype,field,value,kwargs),(PROFILE,'stock_item',None,{'update_modified':False}))
            self.writes.append((doctype,name,field));self.e.data[doctype][name][field]=value
        self.e.f.get_doc=get_doc;self.e.f.db.set_value=set_value
        self.e.f.clear_document_cache=lambda *args:self.cleared.append(args)
        self.execute=load('patches/v1_12/migrate_stock_balance_item_selection.py',dict(frappe=self.e.f))['execute']

    def test_legacy_single_choice_moves_to_multi_selection_without_stock_or_timestamp_changes(self):
        before=copy.deepcopy(self.e.data['Bin']);self.e.profile.modified='UNCHANGED'
        self.assertEqual(self.execute(),{'migrated_profiles':1})
        self.assertEqual([r.item_code for r in self.e.profile.stock_items],['FLV_WATER'])
        self.assertIsNone(self.e.profile.stock_item)
        self.assertEqual(self.e.profile.modified,'UNCHANGED');self.assertEqual(self.e.data['Bin'],before)
        self.assertEqual(self.cleared,[(PROFILE,'STOCK')])

    def test_existing_new_selection_is_preserved_and_legacy_fallback_cleared(self):
        self.e.profile.stock_items=[Row(item_code='TPJ'),Row(item_code='UNTAGGED')]
        self.execute()
        self.assertEqual([r.item_code for r in self.e.profile.stock_items],['TPJ','UNTAGGED'])
        self.assertIsNone(self.e.profile.stock_item)

    def test_repeated_migration_does_not_duplicate_selections(self):
        self.execute();self.assertEqual(self.execute(),{'migrated_profiles':0})
        self.assertEqual(len(self.e.profile.stock_items),1);self.assertEqual(len(self.writes),1)

    def test_other_views_and_empty_legacy_filters_are_untouched(self):
        self.e.profile.stock_item=None
        other=self.e.add(PROFILE,'OTHER',view_type='Service Task Floor',stock_item='TPJ',stock_items=[])
        self.assertEqual(self.execute(),{'migrated_profiles':0})
        self.assertEqual(other.stock_item,'TPJ');self.assertFalse(self.writes)

    def test_failed_child_insert_keeps_the_legacy_selection(self):
        self.fail_insert=True
        with self.assertRaisesRegex(ValueError,'Insert failed'):self.execute()
        self.assertEqual(self.e.profile.stock_item,'FLV_WATER');self.assertEqual(self.e.profile.stock_items,[])
        self.assertFalse(self.writes)

    def test_patch_is_registered_after_model_sync(self):
        patches=(ROOT/'patches.txt').read_text().split('[post_model_sync]',1)[1]
        self.assertIn('cfg_kanban.patches.v1_12.migrate_stock_balance_item_selection',patches)


if __name__ == '__main__':
    unittest.main()
