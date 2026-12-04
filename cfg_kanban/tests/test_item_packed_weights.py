"""Copy-on-assignment Item presets through real office/planner functions.

Fixture documents only: native schema installation and browser/site acceptance
are recorded separately. No Google call, ERP posting or stock movement is made.
"""
import ast
import copy
import sys
import types
import unittest
from unittest.mock import patch

from cfg_kanban.services import item_packed_weights as weights
from cfg_kanban.services import route_planner_model as model
from cfg_kanban.tests import test_office_delivery_trip as office
from cfg_kanban.tests import test_route_planner as planner
from cfg_kanban.tests import test_installation as installation
from cfg_kanban.tests import test_trip_continuation as handover


class TestItemPackedWeights(unittest.TestCase):
    def setUp(self):
        self.b = office.TestOfficeDeliveryTrip(); self.b.setUp()
        self.item = self.b.data['Item']['ITEM1']
        self.item[weights.ITEM_FIELD] = '500'
    def test_item_optional_blank_and_valid_decimal_values(self):
        fake = types.SimpleNamespace(throw=self.b.throw)
        with patch.dict(sys.modules, {'frappe': fake}):
            for supplied, expected in [(None,None),('',None),('   ',None),('500','500'),('0.000001','0.000001'),(' 550.25 ','550.25')]:
                self.item[weights.ITEM_FIELD] = supplied
                weights.validate_item(self.item)
                self.assertEqual(self.item.get(weights.ITEM_FIELD), expected)
    def test_item_rejects_configured_zero_negative_nonfinite_and_invalid_values(self):
        fake = types.SimpleNamespace(throw=self.b.throw)
        with patch.dict(sys.modules, {'frappe': fake}):
            for value in [0, '0', '-1', float('nan'), 'Infinity', True, 'six kg', '500 g', '0.0000001', '1000000001']:
                with self.subTest(value=value):
                    self.item[weights.ITEM_FIELD] = value
                    with self.assertRaises(ValueError): weights.validate_item(self.item)
    def test_server_new_assignment_copies_grams_in_item_stock_uom(self):
        row = self.b.assign(qty=4); self.b.validate()
        self.assertEqual(row.planner_grams_per_stock_uom,500)
        self.assertEqual(row.planner_packed_weight_initialized,1)
        self.assertEqual(row.stock_uom,'Nos'); self.assertFalse(self.b.doc.planner_load_verified)
    def test_bulk_save_initializes_each_new_stock_line_and_preserves_manual_value(self):
        self.b.data['Item']['ITEM2'][weights.ITEM_FIELD]='750'
        first=self.b.assign(n=1,qty=2); second=self.b.assign(n=2,qty=3)
        self.b.validate();self.assertEqual([first.planner_grams_per_stock_uom,second.planner_grams_per_stock_uom],[500,750])
        self.b.doc = self.b.trip();first=self.b.assign(n=1);first.planner_grams_per_stock_uom=550
        self.b.validate();self.assertEqual(first.planner_grams_per_stock_uom,550)
    def test_manual_override_persists_on_save_reopen_and_item_preset_change(self):
        row=self.b.assign();self.b.persist();row.planner_grams_per_stock_uom=550;self.b.persist()
        self.item[weights.ITEM_FIELD]='625'
        reopened=office.document(self.b.data[office.TRIP]['TRIP1'].as_dict())
        reopened._before=office.document(reopened.as_dict());self.b.validate(reopened)
        self.assertEqual(reopened.orders[0].planner_grams_per_stock_uom,550)
        new=self.b.trip();self.b.assign(new);self.b.validate(new)
        self.assertEqual(new.orders[0].planner_grams_per_stock_uom,625)
    def test_an_existing_blank_legacy_row_never_gets_backfilled(self):
        self.item[weights.ITEM_FIELD]=None;row=self.b.assign();self.b.persist()
        row.pop(weights.INITIALIZED,None);row.planner_grams_per_stock_uom=0
        self.b.doc._before=office.document(self.b.doc.as_dict())
        self.item[weights.ITEM_FIELD]='900';self.b.validate()
        self.assertEqual(row.planner_grams_per_stock_uom,0)
    def test_missing_preset_ignores_erp_weight_and_still_accepts_manual_entry(self):
        self.item.update({weights.ITEM_FIELD:None,'weight_per_unit':6,'weight_uom':'Kg'})
        row=self.b.assign();self.b.persist();self.assertFalse(row.planner_grams_per_stock_uom)
        row.planner_grams_per_stock_uom=550;self.b.persist();self.assertEqual(row.planner_grams_per_stock_uom,550)
    def test_cleared_client_default_and_invalid_manual_weight_are_not_silently_replaced(self):
        for value in (0,None,'',-1):
            self.b.doc=self.b.trip();row=self.b.assign();row[weights.INITIALIZED]=1;row[weights.ROW_FIELD]=value
            self.b.validate();self.assertEqual(row.get(weights.ROW_FIELD),value)
    def test_non_stock_or_mismatched_stock_uom_does_not_copy_preset(self):
        self.item.is_stock_item=0;row=self.b.assign();self.b.validate();self.assertFalse(row.planner_grams_per_stock_uom)
        self.item.is_stock_item=1;self.item.stock_uom='Kg';self.b.doc=self.b.trip();row=self.b.assign();self.b.validate()
        self.assertFalse(row.planner_grams_per_stock_uom)
    def test_inbox_supplies_preset_using_permitted_item_read_without_altering_trip(self):
        before=copy.deepcopy(self.b.doc.as_dict())
        data=self.b.ns['get_route_order_inbox']('ROUTE','A')
        row=next(r for r in data['rows'] if r['item_code']=='ITEM1')
        self.assertEqual(row['planner_grams_per_stock_uom'],500)
        self.assertEqual(self.b.doc.as_dict(),before)
        self.item._denied=True
        with self.assertRaises(PermissionError):self.b.ns['get_route_order_inbox']('ROUTE','A')
    def test_default_does_not_mutate_planned_generated_or_running_trips(self):
        for change in [dict(state='Planned'),dict(dispatch_generated_on='TIME'),dict(dispatch_plans=[{}]),dict(open_route_plan='POOL'),dict(driver_route_state='In Progress')]:
            doc=office.Doc(state='Draft',dispatch_plans=[])
            doc.update(change);row=office.Doc(sales_order='SO',sales_order_item='ROW',stock_uom='Nos')
            original=copy.deepcopy(row)
            weights.apply_to_new_assignment(doc,row,self.item,set())
            self.assertEqual(row,original)
        before=office.Doc(state='Planned',dispatch_plans=[])
        doc=office.Doc(state='Draft',dispatch_plans=[]);row=office.Doc(sales_order='SO',sales_order_item='ROW',stock_uom='Nos')
        weights.apply_to_new_assignment(doc,row,self.item,set(),before)
        self.assertFalse(row.planner_grams_per_stock_uom)
    def test_existing_planner_metadata_guard_still_rejects_weight_edits_after_planning(self):
        row=self.b.assign();self.b.persist();before=office.document(self.b.doc.as_dict());before.state='Planned'
        changed=office.document(before.as_dict());changed.orders[0].planner_grams_per_stock_uom=550
        with self.assertRaisesRegex(ValueError,'editable Draft'):model.protect_trip_metadata(changed,before)
    def test_native_installation_pattern_adds_optional_field_and_preserves_it_on_repeat_migrate(self):
        env=installation.TestInstallation();env.setUp();self.addCleanup(env.doCleanups)
        env.install['before_install']();env.sync_app_schema();env.install['after_install']()
        field=env.fields[('Item',weights.ITEM_FIELD)]
        self.assertEqual(field['label'],'Default Packed Grams per Stock UOM')
        self.assertEqual(field['fieldtype'],'Data');self.assertFalse(field.get('reqd'));self.assertFalse(field.get('fetch_from'))
        before=copy.deepcopy(field);env.install['after_migrate']();self.assertEqual(env.fields[('Item',weights.ITEM_FIELD)],before)
        tree=ast.parse((office.ROOT/'hooks.py').read_text())
        events=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='doc_events' for t in n.targets))
        self.assertEqual(events['Item']['validate'],'cfg_kanban.services.item_packed_weights.validate_item')


class TestPackedWeightPlannerAcceptance(unittest.TestCase):
    def setUp(self):
        self.h=planner.TestRoutePlanner();self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.b=self.h.b;self.b.data['Sales Order']['SO1']['items'][0].qty=200
        self.b.data['Item']['ITEM1'][weights.ITEM_FIELD]='500'
        self.doc=self.b.trip();self.doc.stops=self.doc.stops[:1]
        self.doc.update(source_warehouse='SOURCE',vehicle_warehouse='LORRY',sequence_policy='Flexible Order',planner_enabled=1,planner_load_verified=1,expected_return_date=self.doc.trip_date)
        self.doc.stops[0].update(planner_service_minutes=10,planner_window_start='08:00',planner_window_end='17:30',planner_finish_by_close=1)
        self.row=self.b.assign(self.doc,qty=24);self.b.persist(self.doc,name='PACKED-TRIP')
    def test_500_grams_for_24_nos_is_12000_grams_and_capacity_checks_stay_active(self):
        self.assertEqual(self.row.stock_uom,'Nos');self.assertEqual(self.row.planner_grams_per_stock_uom,500)
        saved=self.h.get_doc(office.TRIP,'PACKED-TRIP');capture=self.h.ns['_capture'](saved)
        result=model.readiness(capture)
        self.assertTrue(result['ready'],result['errors']);self.assertEqual(result['total_load_grams'],12000)
        self.assertEqual(result['total_load_grams']/1000,12)
        capture['settings']['capacity_grams']=11999
        self.assertTrue(any('exceeds usable payload' in e for e in model.readiness(capture)['errors']))
    def test_saved_override_remains_550_after_reopen_and_recalculation(self):
        self.row.planner_grams_per_stock_uom=550;self.b.persist(self.doc,name='PACKED-TRIP')
        self.b.data['Item']['ITEM1'][weights.ITEM_FIELD]='700'
        reopened=self.h.get_doc(office.TRIP,'PACKED-TRIP')
        for _ in range(2):
            result=model.readiness(self.h.ns['_capture'](reopened))
            self.assertTrue(result['ready'],result['errors']);self.assertEqual(result['total_load_grams'],13200)
        self.assertEqual(reopened.orders[0].planner_grams_per_stock_uom,550)
    def test_follow_on_bulk_builder_receives_presets_during_its_normal_draft_save(self):
        env=handover.TestFollowOn();env.setUp();self.addCleanup(env.doCleanups)
        env.data['Item']['ITEM1'][weights.ITEM_FIELD]='500'
        result=env.create();child=env.data[office.TRIP][result['trip']]
        self.assertEqual(child.orders[0].planner_grams_per_stock_uom,500)

if __name__=='__main__':unittest.main()
