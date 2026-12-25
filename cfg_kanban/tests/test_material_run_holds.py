"""Operational source holds coexist with native trace reservation and recovery."""
import ast
from contextlib import contextmanager
from contextvars import ContextVar
import unittest
from unittest.mock import Mock
from cfg_kanban.tests.test_material_actuals_yield import Row,functions,frappe_double


class TestMaterialRunHolds(unittest.TestCase):
    def setUp(self):
        self.f=frappe_double();self.f.db.table_exists=Mock(return_value=True)
        self.unit=Row(name='TAG',handling_unit_id='103-18',stock_uom='Nos',current_qty=100,available_qty=100,current_warehouse='F02',inventory_company='CFG')
        self.draws=[Row(name='D'+str(i),source_warehouse='F02',used_qty=q,remaining_qty=0,material_trace=None) for i,q in enumerate((25,50,25),1)]
        self.f.db.sql.return_value=self.draws;self.f.get_doc.return_value=self.unit
        self.actor=ContextVar('test_source_adoption',default=None)
        self.ns=functions('services/material_run_holds.py',['adopting','assert_movement'],{'frappe':self.f,'flt':lambda x:float(x or 0),'ADOPTION':self.actor,'EPS':1e-6,'contextmanager':contextmanager})
        self.ns['adopting']=contextmanager(self.ns['adopting'])
    def reserve(self,qty=25):return self.ns['assert_movement']('Reserve','TAG',{'source_qty_delta':0,'source_reserved_delta':qty},qty,reference_doctype='Stock Entry',reference_name='ENTRY')
    def test_unposted_used_draws_cannot_be_reserved_by_another_manifest(self):
        with self.assertRaisesRegex(ValueError,'held by unposted Material Runs'):self.reserve()
    def test_native_adoption_converts_only_its_own_draw_hold(self):
        with self.ns['adopting'](Row(self.draws[0],source_handling_unit='TAG'),'ENTRY'):
            self.reserve(25)
            with self.assertRaisesRegex(ValueError,'exact held quantity'):self.reserve(26)
        with self.assertRaises(ValueError):self.reserve(25)
    def test_actual_production_trace_reference_can_adopt_only_its_own_entry(self):
        trace=Row(stock_entry='ENTRY')
        self.f.get_doc.side_effect=lambda doctype,name:self.unit if doctype=='CFG Kanban Handling Unit' else trace
        with self.ns['adopting'](Row(self.draws[0],source_handling_unit='TAG'),'ENTRY'):
            self.ns['assert_movement']('Reserve','TAG',{'source_qty_delta':0,'source_reserved_delta':25},25,reference_doctype='CFG Kanban Material Trace',reference_name='TRACE')
            trace.stock_entry='OTHER'
            with self.assertRaises(ValueError):self.ns['assert_movement']('Reserve','TAG',{'source_qty_delta':0,'source_reserved_delta':25},25,reference_doctype='CFG Kanban Material Trace',reference_name='TRACE')

    def test_already_adopted_draws_are_not_double_counted(self):
        self.draws[0].material_trace='TRACE';self.unit.available_qty=75
        with self.ns['adopting'](Row(self.draws[1],source_handling_unit='TAG'),'ENTRY'):self.reserve(50)
    def test_free_unheld_balance_may_be_split_without_taking_held_material(self):
        self.unit.available_qty=125
        self.reserve(25)
        with self.assertRaises(ValueError):self.reserve(26)
    def test_cannot_move_held_source_away_even_when_location_delta_is_zero(self):
        with self.assertRaisesRegex(ValueError,'before moving its warehouse'):
            self.ns['assert_movement']('Location Transfer','TAG',{'source_qty_delta':0,'source_reserved_delta':0},100,'Raw','Stock Entry','TRANSFER')
    def test_existing_wrong_location_can_be_restored_only_by_a_real_native_transfer(self):
        self.unit.current_warehouse='Raw'
        native=Row(docstatus=1,purpose='Material Transfer',company='CFG')
        self.f.get_doc.side_effect=lambda doctype,name:self.unit if doctype=='CFG Kanban Handling Unit' else native
        self.ns['assert_movement']('Location Transfer','TAG',{'source_qty_delta':0,'source_reserved_delta':0},100,'F02','Stock Entry','CORRECTION')
        native.docstatus=0
        with self.assertRaises(ValueError):self.ns['assert_movement']('Location Transfer','TAG',{'source_qty_delta':0,'source_reserved_delta':0},100,'F02','Stock Entry','CORRECTION')
    def test_controlled_manifest_can_reserve_whole_misplaced_tag_only_back_to_original_source(self):
        self.unit.current_warehouse='Raw'
        manifest=Row(source_warehouse='Raw',destination_warehouse='F02',source_company='CFG',destination_company='CFG',lines=[Row(handling_unit='TAG')])
        self.f.get_doc.side_effect=lambda doctype,name:self.unit if doctype=='CFG Kanban Handling Unit' else manifest
        self.ns['assert_movement']('Reserve','TAG',{'source_qty_delta':0,'source_reserved_delta':100},100,reference_doctype='CFG Kanban Movement Manifest',reference_name='CORRECTION')
        manifest.destination_warehouse='Other'
        with self.assertRaises(ValueError):self.ns['assert_movement']('Reserve','TAG',{'source_qty_delta':0,'source_reserved_delta':100},100,reference_doctype='CFG Kanban Movement Manifest',reference_name='OTHER')
    def test_releasing_reservations_does_not_need_to_consume_operational_holds(self):
        self.ns['assert_movement']('Unreserve','TAG',{'source_qty_delta':0,'source_reserved_delta':-25},25)
        self.f.get_doc.assert_not_called()


if __name__=='__main__':unittest.main()
