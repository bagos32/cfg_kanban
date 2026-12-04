"""Real Apply orchestration/Trip validation, synthetic DB and versioned S3 only."""
import copy
import datetime as dt
import gzip
import hashlib
import io
import json
import re
import sys
import types
import unittest
from unittest.mock import Mock, patch
from cfg_kanban.tests import test_route_artifacts as artifact_fixtures
from cfg_kanban.tests.test_vehicle_overview import Row, load
from cfg_kanban.services import route_planner_model as model
from cfg_kanban.services.customer_locations import delivery_pin


class TestGoogleApplication(unittest.TestCase):
    def setUp(self):
        self.f=artifact_fixtures.TestRouteArtifacts();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.h=self.f.h;self.core=self.h.h;self.data=self.h.data;self.frappe=self.h.frappe
        self.core.settings.update(google_operational_reviewed=1,google_operational_review_reference='Synthetic operational scope only',google_apply_enabled=1,google_driver_map_enabled=1)
        self.frappe.conf.cfg_google_route_apply_enabled=1
        self.events=Mock()
        self.ns=load('services/google_route_application.py',dict(frappe=self.frappe,planner=self.h.planner,
            artifacts=types.SimpleNamespace(**self.f.ns),roads=self.h.roads,previews=types.SimpleNamespace(**self.h.ns),
            model=model,copy=copy,dt=dt,gzip=gzip,hashlib=hashlib,io=io,json=json,re=re,delivery_pin=delivery_pin,
            cint=lambda v:int(v or 0),get_datetime=lambda v:dt.datetime.fromisoformat(str(v)),
            now_datetime=lambda:self.core.clock,record=self.events))
        self.ns['_utc_now']=lambda:self.core.clock.replace(tzinfo=dt.timezone.utc)-dt.timedelta(hours=8)
        self.data[self.ns['DOC']]={};outer=self
        class Application(self.core.Doc):
            def insert(doc,**kwargs):
                outer.assertTrue(model._GOOGLE_APPLICATION_WRITE.get());doc.name='RGA-'+str(len(outer.data[outer.ns['DOC']])+1)
                outer.data[doc.doctype][doc.name]=Row(copy.deepcopy(doc.as_dict()));return doc
            def save(doc,**kwargs):
                outer.assertTrue(model._GOOGLE_APPLICATION_WRITE.get())
                outer.data[doc.doctype][doc.name]=Row(copy.deepcopy(doc.as_dict()));return doc
        old=self.frappe.get_doc
        def get_doc(doctype,name=None,**kwargs):
            if isinstance(doctype,dict) and doctype.get('doctype')==self.ns['DOC']:values=copy.deepcopy(doctype)
            elif doctype==self.ns['DOC']:values=copy.deepcopy(self.data[doctype][name])
            else:return old(doctype,name,**kwargs)
            doc=Application(values);doc.flags=Row();return doc
        self.frappe.get_doc=get_doc
        self.f.client.get_object.side_effect=lambda **kw:dict(Body=io.BytesIO(self.f.objects[kw['Key']]))
        # A real authenticated driver session always has an Employee. Configure
        # it before calculating/applying so the approved road basis includes it.
        self.core.b.add('Employee','DRIVER',status='Active',company='A',employee_name='Driver')
        self.data[self.core.office.TRIP]['TRIP1'].driver='DRIVER'
        self.artifact=self.f.create();self.triptype=self.core.office.TRIP
        self.before=copy.deepcopy(self.data[self.triptype]['TRIP1'].as_dict());self.inventory=self.core.inventory()
        self.args=dict(artifact_name=self.artifact,expected_modified=self.before['modified'],reason='Office reviewed the synthetic road plan',event_token='apply-synthetic-token-0001')
    def apply(self,**changes):
        args=dict(self.args,**changes);before=copy.deepcopy(self.data)
        try:return self.ns['apply_proposal'](**args)
        except BaseException:
            self.data.clear();self.data.update(before);raise
    def test_apply_reorders_every_child_index_rebuilds_lifo_and_records_only_metadata(self):
        result=self.apply();trip=self.data[self.triptype]['TRIP1']
        self.assertTrue(result['applied']);self.assertFalse(result['already_recorded'])
        keys=[r['stop_key'] for r in self.before['stops']]
        self.assertEqual([r.stop_key for r in trip.stops],keys[::-1]);self.assertEqual([r.idx for r in trip.stops],[1,2])
        self.assertEqual([r.stop_key for r in trip.orders],keys[::-1]);self.assertEqual([r.idx for r in trip.orders],[1,2])
        self.assertEqual([r.stop_key for r in trip.loading_sequence],keys)
        self.assertEqual(trip.google_route_application,result['application']);self.assertEqual(trip.planning_revision,self.before['planning_revision']+1)
        self.assertEqual(self.inventory,self.core.inventory());self.events.assert_called_once()
        self.assertEqual(self.h.runtime.preview.call_count,1);self.assertEqual(self.f.client.put_object.call_count,1)
        self.assertNotIn('polyline',json.dumps(self.data[self.ns['DOC']],default=str));self.assertFalse(model._GOOGLE_APPLICATION_WRITE.get())
    def test_retry_after_later_trip_edit_returns_receipt_without_reapplying(self):
        first=self.apply();self.data[self.triptype]['TRIP1'].state='Planned'
        replay=self.apply();self.assertTrue(replay['already_recorded']);self.assertEqual(first['application'],replay['application'])
        self.assertEqual(self.f.client.get_object.call_count,1);self.events.assert_called_once()
        with self.assertRaisesRegex(ValueError,'different payload'):self.apply(reason='Changed decision')
    def test_audit_failure_rolls_back_trip_and_receipt_and_resets_trusted_context(self):
        self.events.side_effect=ValueError('Synthetic audit failure')
        with self.assertRaisesRegex(ValueError,'audit failure'):self.apply()
        self.assertEqual(self.data[self.triptype]['TRIP1'].as_dict(),self.before)
        self.assertFalse(self.data[self.ns['DOC']]);self.assertFalse(model._GOOGLE_APPLICATION_WRITE.get())
        self.assertEqual(self.inventory,self.core.inventory())
    def test_site_and_company_review_switches_block_before_s3_read(self):
        self.frappe.conf.cfg_google_route_apply_enabled=0
        with self.assertRaisesRegex(ValueError,'administrator'):self.apply()
        self.f.client.get_object.assert_not_called()
        self.frappe.conf.cfg_google_route_apply_enabled=1;self.data[self.h.planner.SETTINGS]['SETTINGS'].google_operational_reviewed=0
        with self.assertRaises(ValueError):self.apply()
    def test_modified_or_started_trip_is_rejected_without_changes(self):
        self.data[self.triptype]['TRIP1'].modified='2026-11-21 11:00:00'
        with self.assertRaisesRegex(ValueError,'Trip changed'):self.apply()
        self.assertFalse(self.data[self.ns['DOC']]);self.assertEqual(self.inventory,self.core.inventory())
    def test_source_changes_during_s3_read_are_rechecked_under_locks(self):
        old=self.f.client.get_object.side_effect
        def changed(**kw):
            response=old(**kw);self.data['Sales Order']['SO1'].modified='2026-11-21 11:00:00';return response
        self.f.client.get_object.side_effect=changed
        with self.assertRaisesRegex(ValueError,'changed'):self.apply()
        self.assertFalse(self.data[self.ns['DOC']]);self.assertEqual(self.inventory,self.core.inventory())
    def test_hash_mismatch_and_sdk_details_never_change_trip_or_leak(self):
        art=self.f.records[self.artifact];self.f.objects[art['object_key']]=b'bad'
        with self.assertRaisesRegex(ValueError,'verify the versioned'):self.apply()
        self.f.client.get_object.side_effect=RuntimeError('SECRET SDK payload')
        with self.assertRaises(ValueError) as error:self.apply()
        self.assertIsNone(error.exception.__context__);self.assertNotIn('SECRET',str(error.exception))
        self.assertEqual(self.data[self.triptype]['TRIP1'].as_dict(),self.before)
    def test_snapshot_retention_must_cover_planned_return(self):
        self.f.records[self.artifact]['expires_on']=self.core.clock+dt.timedelta(seconds=30)
        with self.assertRaisesRegex(ValueError,'expires before'):self.apply()
        self.assertFalse(self.data[self.ns['DOC']])
    def test_source_permissions_and_snapshot_namespace_are_enforced(self):
        self.data['Sales Order']['SO1']._denied=True
        with self.assertRaises(PermissionError):self.apply()
        self.data['Sales Order']['SO1']._denied=False
        self.f.records[self.artifact]['object_key']='test/cfg-kanban/route-planning/'+'a'*32+'/'+'b'*32+'/proposal.json.gz'
        with self.assertRaisesRegex(ValueError,'identity|namespace'):self.apply()
    def test_google_facts_cannot_be_changed_with_forged_document_flags(self):
        doc=self.core.get_doc(self.triptype,'TRIP1');doc.google_route_application='FAKE';doc.flags.cfg_route_planner_write=True
        with self.assertRaisesRegex(ValueError,'Google application facts'):doc.save()
    def test_normal_desk_datetime_roundtrip_after_apply_remains_editable(self):
        self.apply();stored=self.core.get_doc(self.triptype,'TRIP1')
        doc=self.core.get_doc(json.loads(json.dumps(stored.as_dict(),default=str)))
        doc.stops[0].planner_assisted_service_minutes=5;doc.save()
        self.assertEqual(self.data[self.triptype]['TRIP1'].stops[0].planner_assisted_service_minutes,5)
    def rewrite_snapshot(self,change):
        art=self.f.records[self.artifact];saved=json.loads(gzip.decompress(self.f.objects[art['object_key']]))
        change(saved);raw=model.encode(saved).encode();blob=gzip.compress(raw,mtime=0)
        self.f.objects[art['object_key']]=blob;art.update(content_sha256=hashlib.sha256(raw).hexdigest(),size_bytes=len(blob),uncompressed_size=len(raw))
    def test_warning_or_changed_provider_metrics_cannot_be_applied_even_with_a_matching_hash(self):
        self.rewrite_snapshot(lambda saved:saved['content']['road'].update(traffic_infeasible=True))
        with self.assertRaisesRegex(ValueError,'cannot be applied'):self.apply()
        self.assertEqual(self.inventory,self.core.inventory());self.assertFalse(self.data[self.ns['DOC']])
    def test_missing_or_duplicate_stops_fail_semantic_validation(self):
        self.rewrite_snapshot(lambda saved:saved['content']['proposed'].append(saved['content']['proposed'][0]))
        with self.assertRaisesRegex(ValueError,'cannot be applied'):self.apply()
        self.assertEqual(self.data[self.triptype]['TRIP1'].as_dict(),self.before)
    def test_expired_or_cancelled_snapshot_and_planned_trip_reject_apply(self):
        self.data[self.triptype]['TRIP1'].state='Planned'
        with self.assertRaises(ValueError):self.apply()
        self.data[self.triptype]['TRIP1'].state='Draft';self.f.records[self.artifact]['status']='Expired'
        with self.assertRaisesRegex(ValueError,'expired'):self.apply()
        self.assertFalse(self.data[self.ns['DOC']])
    def test_assisted_apply_requires_arranged_staffing_without_assigning_employees(self):
        self.core.settings.update(google_road_assistant_cost_confirmed=1,google_road_assistant_cost_per_hour=12)
        self.f.base.request('Road Assisted','assisted-application-fixture-01');self.h.worker()
        self.artifact=self.h.panel()['history'][0]['route_artifact'];self.args['artifact_name']=self.artifact
        with self.assertRaisesRegex(ValueError,'staffing'):self.apply()
        original=copy.deepcopy(self.data[self.triptype]['TRIP1'].get('assistant_drivers'))
        result=self.apply(assisted_crew_confirmed=1)
        self.assertEqual(result['mode'],'Road Assisted');self.assertEqual(self.data[self.triptype]['TRIP1'].get('assistant_drivers'),original)
    def test_read_context_explains_applied_receipt_without_running_another_solve(self):
        ready=self.ns['get_apply_context'](self.artifact);self.assertTrue(ready['ready']);self.assertEqual(ready['expected_modified'],self.before['modified'])
        self.apply();context=self.ns['get_apply_context'](self.artifact)
        self.assertFalse(context['ready']);self.assertTrue(context['recorded']['already_recorded']);self.assertEqual(self.h.runtime.preview.call_count,1)
    def driver_module(self):
        operator=Row(employee=self.data[self.triptype]['TRIP1'].driver,kanban_role='Operator')
        ns=load('services/driver_routes.py',dict(frappe=self.frappe,math=__import__('math'),
            cint=lambda v:int(v or 0),flt=lambda v:float(v or 0),now_datetime=lambda:self.core.clock,
            require_operator=lambda *a,**k:(operator,Row(employee=operator.employee)),public_operator=lambda *a:dict()))
        ns['_delivery']=lambda:Row(_require_customer_delivery=lambda op:None)
        module=types.ModuleType('cfg_kanban.services.driver_routes');module.__dict__.update(ns)
        self.addCleanup(patch.stopall);patch.dict(sys.modules,{module.__name__:module}).start()
        return operator,module
    def test_assigned_driver_gets_versioned_google_reference_without_settings_permission_grants(self):
        self.apply();operator,module=self.driver_module()
        self.data[self.triptype]['TRIP1']._denied=True
        result=self.ns['driver_road_view']('TRIP1','synthetic-session')
        self.assertEqual(result['application'],'RGA-1');self.assertEqual(result['trip'],'TRIP1');self.assertNotIn('road',result)
        self.assertLessEqual(self.f.client.generate_presigned_url.call_args.kwargs['ExpiresIn'],60)
        self.assertEqual(self.h.runtime.preview.call_count,1)
        operator.employee='UNASSIGNED'
        with self.assertRaises(PermissionError):self.ns['driver_road_view']('TRIP1','synthetic-session')
    def test_changed_pins_or_policy_stop_driver_geometry_without_changing_delivery_records(self):
        self.apply();self.driver_module();self.core.settings.google_driver_map_enabled=0
        with self.assertRaisesRegex(ValueError,'driver Google'):self.ns['driver_road_view']('TRIP1','synthetic-session')
        self.core.settings.google_driver_map_enabled=1
        self.data[self.triptype]['TRIP1'].stops[0].planner_assisted_service_minutes=4
        with self.assertRaisesRegex(ValueError,'changed'):self.ns['driver_road_view']('TRIP1','synthetic-session')
        self.assertEqual(self.inventory,self.core.inventory())
    def test_loaded_dispatch_and_started_delivery_preserve_applied_road_basis(self):
        self.apply();operator,module=self.driver_module();trip=self.data[self.triptype]['TRIP1']
        trip.state='Planned';trip.driver_route_state='In Progress';trip.dispatch_plans=[]
        self.frappe.get_all=self.core.get_list
        for n in (1,2):
            plan=self.core.b.plan('PLAN'+str(n),n=n,state='Loaded');plan.update(customer='C'+str(n),vehicle_warehouse='LORRY',movement_manifest='MAN'+str(n))
            key=next(row.stop_key for row in trip.stops if row.customer_scan_point=='SITE'+str(n))
            trip.dispatch_plans.append(Row(dispatch_plan=plan.name,stop_key=key))
            self.core.b.add('CFG Kanban Movement Manifest','MAN'+str(n),source_company='A',destination_warehouse='LORRY',dispatch_stock_entry='SE'+str(n))
            self.core.b.add('Stock Entry','SE'+str(n),company='A',docstatus=1)
            quantity=next(row.planned_qty for row in trip.orders if row.stop_key==key)
            self.core.b.allocation('ALLOC'+str(n),quantity,plan=plan.name,n=n,state='Loaded')
        before=self.core.inventory();result=self.ns['driver_road_view']('TRIP1','synthetic-session')
        self.assertEqual(result['application'],'RGA-1');self.assertEqual(self.core.inventory(),before)
        self.assertEqual(self.h.runtime.preview.call_count,1)
    def test_driver_original_source_permission_and_expiry_are_rechecked(self):
        self.apply();self.driver_module();self.data['Sales Order']['SO1']._denied=True
        with self.assertRaises(PermissionError):self.ns['driver_road_view']('TRIP1','synthetic-session')
        self.data['Sales Order']['SO1']._denied=False;self.f.records[self.artifact]['expires_on']=self.core.clock-dt.timedelta(seconds=1)
        with self.assertRaisesRegex(ValueError,'expired'):self.ns['driver_road_view']('TRIP1','synthetic-session')
    def test_driver_snapshot_cannot_expand_access_to_a_different_trip_reference(self):
        self.apply();self.driver_module()
        self.f.records[self.artifact]['source_references_json']=json.dumps([(self.triptype,'ANOTHER-TRIP')])
        with self.assertRaisesRegex(PermissionError,'another Trip'):
            self.ns['driver_road_view']('TRIP1','synthetic-session')
    def test_assistant_access_uses_existing_trip_assignment(self):
        self.apply();operator,module=self.driver_module();operator.employee='ASSISTANT'
        self.data[self.triptype]['TRIP1'].assistant_drivers=[Row(employee='ASSISTANT')]
        # Existing assistant assignment grants the same read-only route access.
        self.assertEqual(self.ns['driver_road_view']('TRIP1','synthetic-session')['trip'],'TRIP1')
    def test_driver_map_request_is_bound_to_selected_application_and_current_order(self):
        self.apply();self.driver_module();self.data[self.triptype]['TRIP1'].stops.reverse()
        for index,row in enumerate(self.data[self.triptype]['TRIP1'].stops,1):row.idx=index
        with self.assertRaisesRegex(ValueError,'changed|sequence'):self.ns['driver_road_view']('TRIP1','synthetic-session')
    def test_receipt_cannot_be_manually_edited_or_deleted(self):
        controller=load('cfg_kanban/doctype/cfg_kanban_google_application/cfg_kanban_google_application.py',dict(frappe=self.frappe,Document=Row))['CFGKanbanGoogleApplication']
        with self.assertRaisesRegex(ValueError,'controlled'):controller.validate(Row())
        with self.assertRaisesRegex(ValueError,'audit history'):controller.on_trash(Row())

if __name__=='__main__':unittest.main()
