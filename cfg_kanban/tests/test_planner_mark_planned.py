"""Desk representation changes must not look like frozen planner edits.

Native Frappe serializes DB floats/timedeltas through JSON; fixtures exercise the
actual Trip guard/controller. No real ERP, Google, S3 or stock is contacted.
"""
import copy
import datetime as dt
from decimal import Decimal
import json
import unittest
from cfg_kanban.services import route_planner_model as model
from cfg_kanban.tests import test_route_planner as planner_fixtures
from cfg_kanban.tests import test_google_route_application as google_fixtures
from cfg_kanban.tests import test_trip_dispatch as dispatch_fixtures
from cfg_kanban.tests import test_office_delivery_trip as office_fixtures
from cfg_kanban.tests.test_route_sheets import Doc


def native_doc(state='Draft'):
    return Doc(state=state,dispatch_plans=[],stops=[Doc(stop_key='STOP',planner_service_minutes=10.0,
        planner_assisted_service_minutes=0.0,planner_window_start=dt.timedelta(hours=8),
        planner_window_end=dt.timedelta(hours=17,minutes=30),planner_finish_by_close=1)],
        orders=[Doc(sales_order='SO',sales_order_item='ROW',planner_grams_per_stock_uom=1500.0)],
        planner_enabled=1,planner_load_verified=1)


def browser_values(doc):
    values=json.loads(json.dumps(doc.as_dict(),default=str))
    for row in values['stops']:
        for field in ('planner_service_minutes','planner_assisted_service_minutes'):
            if row.get(field) is not None:row[field]=int(row[field]) if float(row[field]).is_integer() else row[field]
        for field in ('planner_window_start','planner_window_end'):
            value=row.get(field)
            if value and len(value.split(':')[0])==1:row[field]='0'+value
    for row in values['orders']:
        value=row.get('planner_grams_per_stock_uom')
        if value is not None and float(value).is_integer():row['planner_grams_per_stock_uom']=int(value)
    return office_fixtures.document(values)


class TestMarkPlannedMetadata(unittest.TestCase):
    def test_draft_to_planned_allows_equivalent_db_and_browser_values(self):
        before=native_doc();doc=Doc(browser_values(before));doc.state='Planned';doc.flags=Doc()
        model.protect_trip_metadata(doc,before)

    def test_new_and_editable_drafts_store_receiving_windows_in_whole_seconds(self):
        for before in (None, native_doc()):
            with self.subTest(existing=before is not None):
                doc = native_doc()
                row = doc.stops[0]
                row.planner_window_start = '00:00:00.000001'
                row.planner_window_end = dt.timedelta(hours=19, minutes=49, microseconds=999999)
                model.protect_trip_metadata(doc, before)
                self.assertEqual(row.planner_window_start, '00:00:00')
                self.assertEqual(row.planner_window_end, '19:49:00')
                self.assertEqual(model.clock(row.planner_window_start, dt.date(2026, 12, 11)).hour, 0)

    def test_protected_legacy_windows_keep_saved_precision_across_desk_projection(self):
        for state, generated, approved in (
            ('Planned', False, False),
            ('Draft', True, False),
            ('Draft', False, True),
        ):
            with self.subTest(state=state, generated=generated, approved=approved):
                before = native_doc()
                before.stops[0].planner_window_start = dt.timedelta(hours=15, minutes=49, seconds=6, microseconds=978650)
                before.stops[0].planner_window_end = dt.timedelta(hours=19, minutes=49, microseconds=576000)
                if generated:
                    before.dispatch_generated_on = '2026-12-11 15:50:00'
                if approved:
                    before.google_route_application = 'RGA-LEGACY'
                doc = browser_values(before)
                doc.state = state
                doc.stops[0].update(planner_window_start='15:49:06', planner_window_end='19:49:00')
                model.protect_trip_metadata(doc, before)
                self.assertEqual(doc.stops[0].planner_window_start, before.stops[0].planner_window_start)
                self.assertEqual(doc.stops[0].planner_window_end, before.stops[0].planner_window_end)
                self.assertEqual(model.canonical_planning_metadata(doc), model.canonical_planning_metadata(before))

    def test_protected_windows_still_reject_real_edits(self):
        cases = (
            ('15:49:06.978650', '15:49:07'),
            ('15:49:06.978650', '15:49:06.100'),
            ('15:49:06', '15:49:06.100'),
            ('15:49:06.978650', '15:49'),
        )
        for saved, posted in cases:
            with self.subTest(saved=saved, posted=posted):
                before = native_doc()
                before.stops[0].planner_window_start = saved
                doc = browser_values(before)
                doc.state = 'Planned'
                doc.stops[0].planner_window_start = posted
                with self.assertRaisesRegex(ValueError, 'editable Draft'):
                    model.protect_trip_metadata(doc, before)

    def test_generated_or_started_trip_can_save_equivalent_values_without_unlocking_inputs(self):
        for state,extra in [('Planned',{}),('Draft',dict(dispatch_plans=[Doc(dispatch_plan='PLAN')])),
                ('Draft',dict(dispatch_generated_on='2026-12-01 10:00:00')),('Draft',dict(open_route_plan='POOL')),
                ('Planned',dict(driver_route_state='In Progress'))]:
            with self.subTest(state=state,extra=extra):
                before=native_doc(state);before.update(extra)
                doc=Doc(browser_values(before));doc.flags=Doc();model.protect_trip_metadata(doc,before)
    def test_numeric_representations_and_zero_defaults_are_equivalent(self):
        before=native_doc('Planned')
        for value in (10,10.0,'10.00',Decimal('10.000')):
            with self.subTest(value=value):
                doc=copy.deepcopy(before);doc.stops[0].planner_service_minutes=value
                doc.stops[0].planner_assisted_service_minutes='0.00';doc.planner_enabled='1';doc.planner_load_verified=True
                doc.stops[0].planner_finish_by_close='1';model.protect_trip_metadata(doc,before)
        before=Doc(state='Planned',dispatch_plans=[],stops=[Doc(stop_key='S')],orders=[])
        doc=copy.deepcopy(before);doc.planner_enabled='0';doc.planner_load_verified='0'
        doc.stops[0].update(planner_service_minutes='0',planner_assisted_service_minutes=0,planner_finish_by_close='0')
        model.protect_trip_metadata(doc,before)
    def test_real_planner_changes_stay_blocked_during_status_transition(self):
        changes=[('planner_enabled',0),('planner_load_verified',0),('planner_service_minutes','10.01'),
            ('planner_assisted_service_minutes',5),('planner_window_start','08:00:01'),
            ('planner_window_end','17:29:59'),('planner_finish_by_close',0),('planner_grams_per_stock_uom','1500.000001')]
        for field,value in changes:
            with self.subTest(field=field):
                before=native_doc();doc=Doc(browser_values(before));doc.state='Planned'
                if field in ('planner_enabled','planner_load_verified'):doc[field]=value
                elif field=='planner_grams_per_stock_uom':doc.orders[0][field]=value
                else:doc.stops[0][field]=value
                with self.assertRaisesRegex(ValueError,'editable Draft'):model.protect_trip_metadata(doc,before)
    def test_invalid_or_rounded_time_and_number_do_not_match_valid_values(self):
        for field,value in [('planner_service_minutes','NaN'),('planner_service_minutes','Infinity'),
                ('planner_service_minutes',True),('planner_window_start','08:00:00.0000001'),
                ('planner_window_start','08:00:00+08:00'),('planner_window_start',dt.timedelta(days=1,hours=8))]:
            with self.subTest(field=field,value=value):
                before=native_doc('Planned');doc=copy.deepcopy(before);doc.stops[0][field]=value
                with self.assertRaisesRegex(ValueError,'editable Draft'):model.protect_trip_metadata(doc,before)
    def test_midnight_is_a_real_time_and_cannot_be_cleared_after_freeze(self):
        before=native_doc('Planned');before.stops[0].planner_window_start=dt.timedelta(0)
        doc=copy.deepcopy(before);doc.stops[0].planner_window_start='00:00:00';model.protect_trip_metadata(doc,before)
        doc.stops[0].planner_window_start=None
        with self.assertRaisesRegex(ValueError,'editable Draft'):model.protect_trip_metadata(doc,before)
    def test_duplicate_invalid_rows_still_reject_as_planner_edits_without_type_errors(self):
        before=native_doc('Planned')
        for table,row in [('stops',Doc(stop_key='STOP',planner_service_minutes='invalid')),
                ('orders',Doc(sales_order='SO',sales_order_item='ROW',planner_grams_per_stock_uom='invalid'))]:
            with self.subTest(table=table):
                doc=copy.deepcopy(before);doc[table].append(row)
                with self.assertRaisesRegex(ValueError,'editable Draft'):model.protect_trip_metadata(doc,before)
    def test_comparison_preserves_native_values_and_existing_fingerprints(self):
        before=native_doc();doc=Doc(browser_values(before));doc.state='Planned'
        original=copy.deepcopy(before);raw=model.planning_metadata(before);fingerprint=model.fingerprint(raw)
        expected=dict(enabled=True,verified=True,stops=[('STOP','10.0','','8:00:00','17:30:00',True)],lines=[('SO','ROW','1500.0')])
        self.assertEqual(raw,expected);model.protect_trip_metadata(doc,before)
        self.assertEqual(before,original);self.assertEqual(model.planning_metadata(before),expected)
        self.assertEqual(model.fingerprint(model.planning_metadata(before)),fingerprint)


class TestMarkPlannedController(unittest.TestCase):
    def test_mock_acceptance_then_desk_mark_planned_preserves_lifo_and_receipt(self):
        h=planner_fixtures.TestRoutePlanner();h.setUp();self.addCleanup(h.doCleanups)
        trip=h.data[h.office.TRIP]['TRIP1']
        for row in trip.stops:
            row.planner_service_minutes=10.0;row.planner_window_start=dt.timedelta(hours=8);row.planner_window_end=dt.timedelta(hours=17,minutes=30)
        for row in trip.orders:row.planner_grams_per_stock_uom=1500.0
        run=h.ready();h.decide(run);saved=h.get_doc(h.office.TRIP,'TRIP1');inventory=h.inventory()
        doc=h.get_doc(browser_values(saved));doc.state='Planned';doc.save()
        stored=h.data[h.office.TRIP]['TRIP1']
        self.assertEqual(stored.state,'Planned');self.assertEqual(stored.planner_accepted_run,run.name)
        self.assertEqual(stored.loading_sequence,saved.loading_sequence);self.assertEqual(h.inventory(),inventory)
        h.events.assert_called_once()
    def test_google_apply_then_desk_mark_planned_preserves_snapshot_and_application(self):
        h=google_fixtures.TestGoogleApplication();h.setUp();self.addCleanup(h.doCleanups)
        trip=h.data[h.triptype]['TRIP1']
        for row in trip.stops:
            row.planner_service_minutes=10.0;row.planner_window_start=dt.timedelta(hours=8);row.planner_window_end=dt.timedelta(hours=17,minutes=30)
        for row in trip.orders:row.planner_grams_per_stock_uom=1500.0
        h.f.base.request(token='native-desk-mark-planned-0001');h.h.worker()
        h.artifact=h.h.panel()['history'][0]['route_artifact'];h.args['artifact_name']=h.artifact
        receipt=h.apply();saved=h.core.get_doc(h.triptype,'TRIP1');basis=h.data[h.ns['DOC']][receipt['application']].basis_hash
        inventory=h.core.inventory();calls=h.h.runtime.preview.call_count;uploads=h.f.client.put_object.call_count
        doc=h.core.get_doc(browser_values(saved));doc.state='Planned';doc.save();stored=h.data[h.triptype]['TRIP1']
        self.assertEqual(stored.state,'Planned');self.assertEqual(stored.google_route_application,receipt['application'])
        self.assertEqual(stored.loading_sequence,saved.loading_sequence);self.assertEqual(h.core.inventory(),inventory)
        self.assertEqual(len(h.data[h.ns['DOC']]),1);h.events.assert_called_once()
        self.assertEqual(h.h.runtime.preview.call_count,calls);self.assertEqual(h.f.client.put_object.call_count,uploads)
        # Model the DB's Float and Time reload after normal Frappe field validation.
        for row in stored.stops:
            row.planner_service_minutes=float(row.planner_service_minutes);row.planner_window_start=dt.timedelta(hours=8);row.planner_window_end=dt.timedelta(hours=17,minutes=30)
        for row in stored.orders:row.planner_grams_per_stock_uom=float(row.planner_grams_per_stock_uom)
        self.assertEqual(h.ns['basis'](stored),basis)
        h.driver_module();self.assertEqual(h.ns['driver_road_view']('TRIP1','synthetic-session')['application'],receipt['application'])
    def test_mark_planned_auto_generates_dispatch_with_planner_fields_unchanged(self):
        h=dispatch_fixtures.TestTripDispatch();h.setUp();self.addCleanup(h.doCleanups)
        h.trip.state='Draft';h.trip.planner_enabled=1;h.trip.planner_load_verified=1
        for row in h.trip.stops:
            row.planner_service_minutes=10.0;row.planner_window_start=dt.timedelta(hours=8);row.planner_window_end=dt.timedelta(hours=17,minutes=30)
        for row in h.trip.orders:row.planner_grams_per_stock_uom=1500.0
        h.trip.save();values=browser_values(h.trip);h.browser_reload()
        h.trip.update(Doc(values));h.trip.state='Planned';h.trip.save()
        self.assertEqual(h.data[h.b.ns['TRIP']][h.trip.name].state,'Planned');self.assertTrue(h.plans());h.ledger.assert_not_called()

    def test_mark_planned_with_legacy_window_roundtrip_generates_dispatch(self):
        h = dispatch_fixtures.TestTripDispatch()
        h.setUp()
        self.addCleanup(h.doCleanups)
        h.trip.state = 'Draft'
        h.trip.save()
        # Model a fractional window already saved before whole-second validation.
        saved = h.data[h.b.ns['TRIP']][h.trip.name]
        original = dt.timedelta(hours=15, minutes=49, seconds=6, microseconds=978650)
        saved.stops[0].planner_window_start = original
        values = browser_values(saved)
        values.stops[0].planner_window_start = '15:49:06'
        h.browser_reload()
        h.trip.update(Doc(values))
        h.trip.state = 'Planned'
        h.trip.save()
        stored = h.data[h.b.ns['TRIP']][h.trip.name]
        self.assertEqual(stored.state, 'Planned')
        self.assertEqual(stored.stops[0].planner_window_start, original)
        self.assertTrue(h.plans())
        h.ledger.assert_not_called()

if __name__=='__main__':unittest.main()
