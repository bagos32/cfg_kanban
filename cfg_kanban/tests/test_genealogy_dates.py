"""Actual genealogy sort behavior with Date, Datetime and missing dates."""
from datetime import date, datetime
from unittest import TestCase
from cfg_kanban.tests.genealogy_fixture import Fixture


class TestGenealogyDateSorting(TestCase):
    def setUp(self):
        self.fx=Fixture();self.addCleanup(self.fx.close);self.api=self.fx.service
    def test_mixed_date_datetime_and_iso_text_sort_chronologically(self):
        values=[datetime(2026,11,12,10),'2026-11-12T09:00:00',date(2026,11,12),None]
        ordered=sorted(values,key=self.api._date_sort_key)
        self.assertEqual(ordered,[None,date(2026,11,12),'2026-11-12T09:00:00',datetime(2026,11,12,10)])
    def test_depth_remains_primary_then_packed_date_then_visible_code(self):
        rows=[dict(visible_code='LATE',level=-1,packed_on=datetime(2026,11,12,10)),
              dict(visible_code='FAR',level=-2,packed_on=None),
              dict(visible_code='EARLY',level=-1,packed_on='2026-11-12T09:00:00'),
              dict(visible_code='NONE',level=-1,packed_on=None)]
        self.assertEqual([r['visible_code'] for r in self.api._sort_units(rows)],['NONE','EARLY','LATE','FAR'])
    def test_native_and_iso_same_timestamp_have_visible_code_tie_break(self):
        rows=[dict(visible_code='B',level=1,packed_on=datetime(2026,11,12,9)),
              dict(visible_code='A',level=1,packed_on='2026-11-12 09:00:00')]
        self.assertEqual([r['visible_code'] for r in self.api._sort_units(rows)],['A','B'])
    def test_screen_and_fixed_print_accept_mixed_packed_dates(self):
        self.fx.update('CFG Kanban Handling Unit','HU-A',packed_on='2026-11-12 10:00:00')
        data=self.api.get_handling_unit_genealogy(handling_unit='HU-A')
        self.assertTrue(data['activated']);self.assertIn('2026-11-12',self.api.get_handling_unit_genealogy_print('HU-A')['html'])
