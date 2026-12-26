"""Operational source holds coexist with native trace reservation and recovery."""
import ast
import copy
import sys
import types
from contextlib import contextmanager
from contextvars import ContextVar
import unittest
from unittest.mock import Mock, patch
from cfg_kanban.tests.test_material_actuals_yield import Row,functions,frappe_double
from cfg_kanban.services.handling_unit_math import event_deltas, apply_balance_delta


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

    def test_posting_own_reserved_stock_preserves_another_runs_unused_hold(self):
        self.unit.current_qty=200;self.unit.reserved_qty=100;self.unit.available_qty=100
        self.draws[:]=[Row(name='OLD',source_warehouse='F02',used_qty=0,remaining_qty=100,material_trace=None),
            Row(name='OWN',source_warehouse='F02',used_qty=100,remaining_qty=0,material_trace='TRACE')]
        before=copy.deepcopy(self.draws)
        for _ in range(2):
            delta=event_deltas('Production Consume',50,release_reserved=True)
            self.ns['assert_movement']('Production Consume','TAG',delta,50,
                reference_doctype='Stock Entry',reference_name='ENTRY')
            values=apply_balance_delta(self.unit.current_qty,self.unit.reserved_qty,
                qty_delta=delta['source_qty_delta'],reserved_delta=delta['source_reserved_delta'])
            self.unit.current_qty,self.unit.reserved_qty,self.unit.available_qty=map(float,values)
        self.assertEqual((self.unit.current_qty,self.unit.reserved_qty,self.unit.available_qty),(100,0,100))
        self.assertEqual(self.draws,before)
        with self.assertRaises(ValueError):self.reserve(1)

    def test_unreserved_consumption_still_cannot_take_another_runs_hold(self):
        self.unit.current_qty=200;self.unit.reserved_qty=100;self.unit.available_qty=100
        for event in ('Production Consume','Deliver','Stock Withdrawal','WIP Bin Load','Split','Reconcile Decrease'):
            with self.subTest(event=event),self.assertRaisesRegex(ValueError,'only 0'):
                self.ns['assert_movement'](event,'TAG',event_deltas(event,1),1)

    def test_reserved_outflows_do_not_consume_unreserved_floor_claims(self):
        self.unit.current_qty=200;self.unit.reserved_qty=100;self.unit.available_qty=100
        for event in ('Production Consume','Deliver','Stock Withdrawal','WIP Bin Load'):
            with self.subTest(event=event):
                self.ns['assert_movement'](event,'TAG',event_deltas(event,50,release_reserved=True),50)

    def test_partial_reservation_release_charges_only_the_unreserved_remainder(self):
        self.unit.current_qty=200;self.unit.reserved_qty=100;self.unit.available_qty=110
        deltas={'source_qty_delta':-50,'source_reserved_delta':-25}
        with self.assertRaises(ValueError):self.ns['assert_movement']('Production Consume','TAG',deltas,50)
        self.unit.available_qty=125
        self.ns['assert_movement']('Production Consume','TAG',deltas,50)

    def test_consumption_keeps_the_same_draws_unused_carry_forward_protected(self):
        self.draws[:]=[Row(name='CARRY',source_warehouse='F02',used_qty=50,remaining_qty=50,material_trace='TRACE')]
        self.unit.current_qty=100;self.unit.reserved_qty=50;self.unit.available_qty=50
        self.ns['assert_movement']('Production Consume','TAG',event_deltas('Production Consume',50,release_reserved=True),50)
        with self.assertRaises(ValueError):self.reserve(1)

    def test_nonreserved_free_stock_remains_usable_without_releasing_a_reservation(self):
        self.unit.current_qty=150;self.unit.reserved_qty=25;self.unit.available_qty=125
        self.ns['assert_movement']('Production Consume','TAG',event_deltas('Production Consume',25),25)
        with self.assertRaises(ValueError):
            self.ns['assert_movement']('Production Consume','TAG',event_deltas('Production Consume',26),26)


class TestReservedMaterialRunPosting(unittest.TestCase):
    """Run the real ledger writer, hold guard and balance math together."""
    def setUp(self):
        from cfg_kanban.tests.test_container_repacking import RepackHarness, HU, LEDGER
        self.h=RepackHarness();self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.HU,self.LEDGER=HU,LEDGER
        self.unit=self.h.data[HU]['S']
        self.unit.update(handling_unit_id='103-20',item_code='PLS_WR1,5',stock_uom='Nos',
            current_qty=200,reserved_qty=100,available_qty=100)
        self.draws=[Row(name='KMD-40',source_warehouse='STORE',used_qty=0,remaining_qty=100,material_trace=None),
            Row(name='KMD-41',source_warehouse='STORE',used_qty=50,remaining_qty=0,material_trace='TRACE'),
            Row(name='KMD-42',source_warehouse='STORE',used_qty=50,remaining_qty=0,material_trace='TRACE')]
        original_sql=self.h.frappe.db.sql
        self.h.frappe.db.sql=lambda query,*a,**kw:copy.deepcopy(self.draws) if 'tabCFG Kanban Operation Material Draw' in query else original_sql(query,*a,**kw)
        ns=functions('services/material_run_holds.py',['adopting','assert_movement'],dict(
            frappe=self.h.frappe,flt=lambda x:float(x or 0),ADOPTION=ContextVar('posting_adoption',default=None),EPS=1e-6))
        module=types.SimpleNamespace(assert_movement=ns['assert_movement'])
        modules=patch.dict(sys.modules,{'cfg_kanban.services.material_run_holds':module})
        modules.start();self.addCleanup(modules.stop)

    def consume(self,key,qty=50):
        return self.h.service.post_quantity_event(event_type='Production Consume',qty=qty,stock_uom='Nos',
            idempotency_key=key,source_handling_unit='S',reference_doctype='Stock Entry',
            reference_name='MAT-STE-12361',release_reserved=True)

    def test_two_reserved_lines_post_once_and_other_floor_hold_survives(self):
        before=copy.deepcopy(self.draws)
        for key in ('production-consume:TRACE:LINE41','production-consume:TRACE:LINE42'):
            first=self.consume(key);second=self.consume(key)
            self.assertEqual(first.name,second.name)
        self.assertEqual(len(self.h.data[self.LEDGER]),2)
        self.assertEqual((self.unit.current_qty,self.unit.reserved_qty,self.unit.available_qty),(100,0,100))
        self.assertEqual(self.draws,before)
        with self.assertRaisesRegex(ValueError,'held by unposted Material Runs'):
            self.h.service.post_quantity_event(event_type='Reserve',qty=1,stock_uom='Nos',
                idempotency_key='UNRELATED',source_handling_unit='S')
        self.assertEqual(len(self.h.data[self.LEDGER]),2)

    def test_release_reserved_cannot_bypass_the_native_reserved_balance(self):
        self.unit.reserved_qty=25;self.unit.available_qty=175
        before=copy.deepcopy(self.unit)
        with self.assertRaisesRegex(ValueError,'reserved quantity cannot be negative'):self.consume('TOO-LARGE')
        self.assertEqual(self.unit,before);self.assertFalse(self.h.data[self.LEDGER])

    def test_final_manufacture_excludes_the_two_posted_fifty_unit_lines(self):
        from cfg_kanban.tests.test_material_run_receipts import TestMaterialRunReceiptActuals
        for key in ('LINE41','LINE42'):self.consume(key)
        consumed=-sum(row.source_qty_delta for row in self.h.data[self.LEDGER].values())
        receipt=TestMaterialRunReceiptActuals();receipt.setUp();self.addCleanup(receipt.doCleanups)
        receipt.order.qty=100;receipt.order.required_items[0].required_qty=100;receipt.job.for_quantity=100
        receipt.draws=[Row(receipt.draw,name='D41',used_qty=50,material_trace_line='L41'),
            Row(receipt.draw,name='D42',used_qty=50,material_trace_line='L42')]
        receipt.settled_trace.lines=[Row(receipt.settled_line,name='L41',qty=50),Row(receipt.settled_line,name='L42',qty=50)]
        receipt.posted_qty=consumed;receipt.entry.items[0]=receipt.input(100)
        receipt.entry.items[-1].qty=receipt.entry.items[-1].transfer_qty=100
        receipt.reconcile();self.assertEqual(receipt.reconcile(),[])
        self.assertEqual([row.name for row in receipt.entry.items],['FG'])
        self.assertEqual(consumed,100);self.assertEqual(self.draws[0].remaining_qty,100)


if __name__=='__main__':unittest.main()
