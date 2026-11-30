"""Actual preview service + Trip readiness, with DB/RQ/socket/Google doubles only."""
import copy
import datetime as dt
import json
from pathlib import Path
import re
import sys
import types
import unittest
from unittest.mock import Mock, patch

from cfg_kanban.integrations import google_route_optimizer as google
from cfg_kanban.integrations import google_road_details as details
from cfg_kanban.integrations import google_route_profiles as profiles
from cfg_kanban.services import route_planner_model as model
from cfg_kanban.tests import test_route_planner as harness
from cfg_kanban.tests.test_vehicle_overview import Row, load


class TestGooglePreview(unittest.TestCase):
    def setUp(self):
        self.h=harness.TestRoutePlanner();self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.frappe=self.h.frappe;self.data=self.h.data;self.jobs=[];self.published=[];self.job=None
        self.frappe.update(conf=Row(cfg_google_route_preview_enabled=1),local=Row(site='test.site'),flags=Row())
        self.frappe.db.rollback=Mock()
        self.h.settings.update(google_preview_enabled=1,google_preview_reviewed=1,google_preview_limit=3,
            google_terms_url='https://example.test/terms',google_privacy_url='https://example.test/privacy',
            google_review_reference='Review of transient preview',google_agreement_type='Standard non-EEA')
        self.h.b.add('User','planner@example.com',enabled=1)
        self.config=dict(fingerprint='CONFIG',project='cfg-route-test',scope=dict(connection_profile='company-test'))
        self.connection=Row(_read_configuration=Mock(return_value=self.config))
        self.runtime=Row(preview=Mock(side_effect=lambda config,payload:dict(proposal=model.mock_solve(payload))))
        self.planner=types.SimpleNamespace(**self.h.ns)
        self.roads=types.SimpleNamespace(**load('services/google_road_preview.py',dict(frappe=self.frappe,details=details,model=model,copy=copy,re=re,dt=dt)))
        self.ns=load('services/google_route_preview.py',dict(frappe=self.frappe,planner=self.planner,
            model=model,google=google,runtime=self.runtime,connection=self.connection,re=re,roads=self.roads,
            now_datetime=lambda:self.h.clock,get_datetime=lambda value:dt.datetime.fromisoformat(str(value))))
        self.data[self.ns['DOC']]={};outer=self
        class PreviewDoc(self.h.Doc):
            def insert(doc,**kwargs):
                outer.controller.validate(doc)
                doc.name='GPR-'+str(len(outer.data[outer.ns['DOC']])+1)
                outer.data[outer.ns['DOC']][doc.name]=Row(copy.deepcopy(doc.as_dict()))
                return doc
            def save(doc,**kwargs):
                outer.controller.validate(doc)
                outer.data[outer.ns['DOC']][doc.name]=Row(copy.deepcopy(doc.as_dict()))
                return doc
        self.PreviewDoc=PreviewDoc
        self.controller=load('cfg_kanban/doctype/cfg_kanban_google_preview/cfg_kanban_google_preview.py',
            dict(frappe=self.frappe,Document=PreviewDoc))['CFGKanbanGooglePreview']
        original=self.h.get_doc
        def get_doc(doctype,name=None,**kwargs):
            if isinstance(doctype,dict) and doctype.get('doctype')==self.ns['DOC']:values=copy.deepcopy(doctype)
            elif doctype==self.ns['DOC']:values=copy.deepcopy(self.data[doctype][name])
            else:return original(doctype,name,**kwargs)
            result=PreviewDoc(values);result.flags=Row();return result
        self.frappe.get_doc=get_doc
        def enqueue(method,**kwargs):
            self.assertEqual(method,self.ns['METHOD']);self.assertEqual(kwargs['queue'],'short')
            self.assertEqual(kwargs['timeout'],180 if (self.data[self.ns['DOC']][kwargs['preview_name']].get('request_mode') or '').startswith('Road ') else 90);self.assertTrue(kwargs['enqueue_after_commit'])
            self.jobs.append(Row(kwargs=dict(site=self.frappe.local.site,method=method,
                user=self.frappe.session.user,kwargs=dict(preview_name=kwargs['preview_name']))))
        self.frappe.enqueue=enqueue
        self.frappe.publish_realtime=lambda *args,**kwargs:self.published.append((args,copy.deepcopy(kwargs)))
        rq=types.ModuleType('rq');rq.get_current_job=lambda:self.job
        item=patch.dict(sys.modules,{'rq':rq});item.start();self.addCleanup(item.stop)
        self.token='preview-fixture-token-0001'
    def request(self,token=None):
        return self.ns['request_preview']('TRIP1',self.data[self.h.office.TRIP]['TRIP1'].modified,token or self.token)
    def worker(self):
        self.job=self.jobs[-1];self.frappe.local.job=Row(method=self.ns['METHOD'])
        return self.ns['run_preview'](**self.job.kwargs['kwargs'])
    def panel(self):return self.ns['get_preview_panel']('TRIP1')
    def assert_no_business_changes(self,before):
        self.assertEqual(before,{k:v for k,v in self.data.items() if k!=self.ns['DOC']})
    def test_complete_two_stop_preview_is_private_transient_and_never_applies_or_posts(self):
        before=copy.deepcopy({k:v for k,v in self.data.items() if k!=self.ns['DOC']})
        receipt=self.request();self.assertEqual(receipt['status'],'Queued');self.assertEqual(len(self.jobs),1)
        self.assertFalse(self.h.commits)
        outcome=self.worker();self.assertEqual(outcome,dict(state='Preview Sent',code='OK',live_trip_acceptance=False))
        self.runtime.preview.assert_called_once();self.assertEqual(len(self.published),1)
        (event,content),options=self.published[0]
        self.assertEqual(event,self.ns['EVENT']);self.assertEqual(options,
            dict(room='user:planner@example.com',user='planner@example.com',after_commit=False))
        self.assertEqual([r['stop_key'] for r in content['proposed']],
            [r.stop_key for r in self.data[self.h.office.TRIP]['TRIP1'].stops][::-1])
        self.assert_no_business_changes(before)
        for persisted in (self.data[self.ns['DOC']],self.jobs,outcome,self.panel()):
            text=json.dumps(persisted,default=str)
            for forbidden in ('proposed','start_time','end_time','response_json','travelDistanceMeters','visits'):
                self.assertNotIn('"'+forbidden+'"',text)
        self.assertEqual(self.panel()['history'][0]['status'],'Preview Sent')
        self.assertFalse(self.panel()['live_trip_acceptance'])
    def test_duplicate_request_and_worker_do_not_solve_or_charge_again(self):
        original=self.request();self.assertEqual(self.request(),original);self.assertEqual(len(self.jobs),1)
        self.worker();self.assertEqual(self.request()['status'],'Preview Sent');self.worker()
        self.runtime.preview.assert_called_once();self.assertEqual(len(self.published),1)
        self.assertEqual(len(self.data[self.ns['DOC']]),1)
    def test_another_user_cannot_hijack_an_active_request(self):
        self.request();self.frappe.session.user='other@example.com'
        with self.assertRaisesRegex(ValueError,'already queued'):self.request('different-request-token-0001')
        self.assertEqual(len(self.jobs),1);self.assertNotIn('request_token',self.panel()['history'][0])
    def test_one_active_request_and_conservative_attempt_cap(self):
        self.request()
        with self.assertRaisesRegex(ValueError,'already queued'):self.request('different-request-token-0001')
        self.worker();self.request('different-request-token-0001');self.worker()
        self.request('different-request-token-0002');self.worker()
        with self.assertRaisesRegex(ValueError,'limit reached'):self.request('different-request-token-0003')
        self.assertEqual(self.runtime.preview.call_count,3);self.assertFalse(self.panel()['ready'])
    def test_default_off_review_and_connection_failures_block_before_queue(self):
        for field,label in (('google_preview_enabled','Enable Google Trip Preview'),
                ('google_preview_reviewed','Preview Data Handling Reviewed'),
                ('google_review_reference','Agreement Review Reference'),
                ('google_terms_url','Public Application Terms URL'),
                ('google_privacy_url','Public Application Privacy URL')):
            old=self.h.settings.get(field);self.h.settings[field]=None
            with self.assertRaisesRegex(ValueError,label):self.request()
            self.h.settings[field]=old
        self.frappe.conf.cfg_google_route_preview_enabled=0
        self.assertFalse(self.panel()['ready'])
        with self.assertRaisesRegex(ValueError,'explicitly enable'):self.request()
        self.assertFalse(self.jobs);self.runtime.preview.assert_not_called()

    def test_missing_company_setup_lists_all_fields_and_keeps_configured_limit_visible(self):
        for field in ('google_preview_enabled','google_preview_reviewed','google_review_reference','google_terms_url','google_privacy_url'):
            self.h.settings[field]=None
        panel=self.panel()
        self.assertFalse(panel['ready']);self.assertEqual(panel['attempts_used'],0);self.assertEqual(panel['attempts_limit'],3)
        self.assertEqual(panel['settings'],'SETTINGS');self.assertIsNone(panel['terms_url']);self.assertIsNone(panel['privacy_url'])
        text='\n'.join(panel['errors'])
        for label in ('Enable Google Trip Preview','Preview Data Handling Reviewed','Agreement Review Reference',
                'Public Application Terms URL','Public Application Privacy URL'):
            self.assertIn(label,text)
        self.assertNotIn(model.MOCK_NOTICE,panel['warnings']);self.assertFalse(self.jobs)
        self.connection._read_configuration.assert_not_called();self.runtime.preview.assert_not_called()

    def test_google_warning_projection_keeps_sequence_requirement_and_mock_notice_stays_in_mock(self):
        trip=self.data[self.h.office.TRIP]['TRIP1'];trip.sequence_policy='Planned Order'
        self.assertTrue(any('Planned Order is preserved' in warning for warning in self.panel()['warnings']))
        self.assertNotIn(model.MOCK_NOTICE,self.panel()['warnings'])
        _snapshot,readiness=self.planner._ready(self.planner._authorize('TRIP1'))
        self.assertIn(model.MOCK_NOTICE,readiness['warnings'])

    def test_no_settings_record_returns_setup_blocker_and_unconfigured_limit(self):
        self.data[self.planner.SETTINGS].clear()
        panel=self.panel()
        self.assertFalse(panel['ready']);self.assertIsNone(panel['attempts_limit']);self.assertIsNone(panel['settings'])
        self.assertTrue(any('Create Company Planner Settings' in error for error in panel['errors']))
        self.assertFalse(self.jobs);self.runtime.preview.assert_not_called()
    def test_changed_trip_or_protected_dispatch_blocks_before_network(self):
        self.request();self.data[self.h.office.TRIP]['TRIP1'].modified='2026-11-21 11:00:00'
        self.assertEqual(self.worker()['code'],'STALE');self.runtime.preview.assert_not_called()
        self.assertEqual(self.published,[])
    def test_source_settings_or_configuration_change_during_solve_discards_content(self):
        for mutate in (lambda:self.data[self.h.office.TRIP]['TRIP1'].update(modified='2026-11-21 12:00:00'),
                lambda:self.h.settings.update(modified='2026-11-21 12:00:00'),lambda:self.config.update(fingerprint='OTHER')):
            self.setUp()
            def changed(config,payload):result=dict(proposal=model.mock_solve(payload));mutate();return result
            self.runtime.preview.side_effect=changed;self.request();result=self.worker()
            self.assertEqual(result['code'],'STALE');self.assertEqual(self.published,[])
    def test_revoked_company_trip_and_source_access_never_publishes_result(self):
        for doctype,name in [('Company','A'),(self.h.office.TRIP,'TRIP1'),('Sales Order','SO1'),('CFG Kanban Customer Scan Point','SITE1')]:
            self.setUp();self.request()
            def revoke(config,payload):
                self.data[doctype][name]._denied=True
                return dict(proposal=model.mock_solve(payload))
            self.runtime.preview.side_effect=revoke
            self.assertEqual(self.worker()['code'],'AUTHORITY');self.assertEqual(self.published,[])
    def test_provider_secret_or_raw_response_never_enters_failure_audit_or_rq(self):
        self.runtime.preview.side_effect=RuntimeError('SENSITIVE raw route response / AWS token')
        self.request();result=self.worker()
        self.assertEqual(result['code'],'UNEXPECTED');self.assertFalse(self.published)
        self.assertNotIn('SENSITIVE',json.dumps([self.data[self.ns['DOC']],result],default=str))
        self.assertEqual(self.request()['status'],'Failed');self.runtime.preview.assert_called_once()
    def test_api_errors_and_publish_failure_retain_metadata_only(self):
        self.runtime.preview.side_effect=google.RouteOptimizationError('QUOTA');self.request()
        self.assertEqual(self.worker()['code'],'QUOTA')
        self.runtime.preview.side_effect=lambda config,payload:dict(proposal=model.mock_solve(payload))
        self.request('different-request-token-0001')
        self.frappe.publish_realtime=Mock(side_effect=RuntimeError('SENSITIVE content in publisher'))
        self.assertEqual(self.worker()['code'],'DELIVERY')
        self.assertEqual(self.panel()['history'][0]['outcome_code'],'DELIVERY')
    def test_direct_worker_call_and_wrong_user_or_method_cannot_solve(self):
        receipt=self.request();self.assertEqual(self.ns['run_preview'](receipt['name'])['code'],'WORKER_REQUIRED')
        self.job=self.jobs[-1];self.frappe.local.job=Row(method='unrelated')
        self.assertEqual(self.ns['run_preview'](receipt['name'])['code'],'WORKER_REQUIRED')
        self.runtime.preview.assert_not_called()

    def test_disabled_requesting_user_cannot_run_a_pending_paid_preview(self):
        self.request();self.data['User']['planner@example.com'].enabled=0
        self.assertEqual(self.worker()['code'],'AUTHORITY');self.runtime.preview.assert_not_called()
        self.assertFalse(self.published)
    def test_interrupt_is_controlled_and_old_worker_cannot_publish_after_it(self):
        receipt=self.request()
        with self.assertRaisesRegex(ValueError,'two minutes'):self.ns['mark_interrupted'](receipt['name'])
        self.h.clock+=dt.timedelta(seconds=121)
        self.assertEqual(self.ns['mark_interrupted'](receipt['name'])['status'],'Interrupted')
        self.assertEqual(self.worker()['state'],'Interrupted');self.runtime.preview.assert_not_called()
        self.assertEqual(self.ns['mark_interrupted'](receipt['name'])['status'],'Interrupted')
    def test_lost_bus_result_is_not_retrievable_or_automatically_resolved(self):
        self.request();self.worker();self.published.clear()
        for _ in range(3):self.panel();self.request()
        self.runtime.preview.assert_called_once();self.assertEqual(self.published,[])
    def test_permission_hooks_only_deny_and_audit_cannot_be_manually_changed_or_deleted(self):
        receipt=self.request();doc=self.frappe.get_doc(self.ns['DOC'],receipt['name'])
        self.assertIsNone(self.ns['preview_has_permission'](doc,ptype='read'))
        self.data[self.h.office.TRIP]['TRIP1']._denied=True
        self.assertFalse(self.ns['preview_has_permission'](doc,ptype='read'))
        with self.assertRaisesRegex(ValueError,'controlled'):self.controller.validate(doc)
        with self.assertRaisesRegex(ValueError,'retained'):self.controller.on_trash(doc)
    def test_schema_contains_no_provider_content_and_settings_are_default_off(self):
        root=Path(__file__).resolve().parents[1]
        definition=json.loads((root/'cfg_kanban/doctype/cfg_kanban_google_preview/cfg_kanban_google_preview.json').read_text())
        self.assertTrue(definition['track_changes'])
        self.assertFalse(any(r['fieldtype'] in ('Code','Text','Long Text','Small Text','HTML','Geolocation') for r in definition['fields']))
        self.assertTrue(all(not any(r.get(p) for p in ('write','create','delete','export','print')) for r in definition['permissions']))
        setup=json.loads((root/'cfg_kanban/doctype/cfg_kanban_route_planner_settings/cfg_kanban_route_planner_settings.json').read_text())
        fields={f['fieldname']:f for f in setup['fields']}
        self.assertEqual(fields['google_preview_enabled']['default'],'0')
        self.assertEqual(fields['provider']['options'],'Mock (test only)')

    def test_only_administrators_can_enable_or_change_reviewed_preview_policy(self):
        setup=self.h.get_doc(self.planner.SETTINGS,'SETTINGS')
        setup._before=Row(copy.deepcopy(setup.as_dict()));setup._before.google_preview_enabled=0
        with self.assertRaises(PermissionError):self.planner.validate_settings(setup)
        self.h.b.roles=['System Manager']
        self.h.b.add('Country','Malaysia')
        setup.update(google_connection_profile='company-test',google_billing_country='Malaysia')
        self.planner.validate_settings(setup)

    def test_preview_enablement_requires_explicit_review_and_keeps_url_validation(self):
        self.h.b.add('Country','Malaysia')
        setup=self.h.get_doc(self.planner.SETTINGS,'SETTINGS')
        setup.update(google_connection_profile='company-test',google_billing_country='Malaysia')
        profiles.validate_settings(setup,self.planner.office._read)
        for name,value in [('google_preview_reviewed',0),('google_connection_profile',None),
                ('google_terms_url',None),('google_agreement_type','Not Reviewed'),('google_preview_limit',21)]:
            candidate=self.h.get_doc(self.planner.SETTINGS,'SETTINGS')
            candidate.update(google_connection_profile='company-test',google_billing_country='Malaysia')
            candidate[name]=value
            with self.assertRaises(ValueError):profiles.validate_settings(candidate,self.planner.office._read)


if __name__=='__main__':unittest.main()
