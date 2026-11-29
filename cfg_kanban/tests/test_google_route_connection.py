"""Run real probe functions with native queue/auth/config doubles, never an actual API."""
import datetime as dt
import hashlib
from importlib.metadata import PackageNotFoundError
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
import types
import unittest
from unittest.mock import Mock, patch

from cfg_kanban.integrations import google_route_optimizer as google
from cfg_kanban.integrations import google_route_runtime as runtime
from cfg_kanban.integrations import google_route_profiles as profiles
from cfg_kanban.services import route_planner_model as model
from cfg_kanban.tests.test_google_route_optimizer import credential_info
from cfg_kanban.tests.test_vehicle_overview import Row, load


class TestGoogleRouteConnection(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'google.json';self.path.write_text(json.dumps(credential_info()));self.path.chmod(0o600)
        prefix=Path(self.temp.name)/'runtime';(prefix/'bin').mkdir(parents=True)
        (prefix/'bin/python').symlink_to(sys.executable)
        (prefix/'pyvenv.cfg').write_text('include-system-site-packages = false\n')
        self.python=str(prefix/'bin/python')
        self.jobs={};self.enqueued=[];self.active=None;self.roles={'System Manager'};self.locks={}
        self.guard=threading.RLock();outer=self
        class Cache:
            def make_key(self,key):return outer.frappe.local.site+':'+key
            def lock(self,key,timeout,blocking_timeout):
                assert timeout==15 and blocking_timeout==3
                with outer.guard:return outer.locks.setdefault(key,threading.RLock())
        class Job:
            def __init__(self,job_id,method,values):
                self.id=outer.frappe.local.site+'::'+job_id;self.origin='bench-short';self.state='queued';self.result=None
                self.kwargs=dict(site=outer.frappe.local.site,user=outer.frappe.session.user,method=method,kwargs=values)
            def get_status(self):return self.state
        self.Job=Job
        self.frappe=Row(conf=dict(cfg_google_route_probe_enabled=1,cfg_google_route_project_id='cfg-route-test',
            cfg_google_route_credentials_file=str(self.path),cfg_google_route_python=self.python),session=Row(user='admin@example.com'),
            local=Row(site='site.test',flags=Row()),flags=Row(),cache=Cache(),PermissionError=PermissionError,
            only_for=self.only_for,throw=self.throw,enqueue=self.enqueue,
            get_doc=Mock(side_effect=AssertionError('Probe must not read or write ERP documents')),
            db=Row(sql=Mock(side_effect=AssertionError('Probe must not move or query stock'))))
        self.client=Mock();self.client.validate.return_value=dict(google_auth_version=runtime.GOOGLE_AUTH_VERSION,
            requests_version=runtime.REQUESTS_VERSION,python_executable=self.python,
            python_prefix=str(Path(self.python).parent.parent),helper_process_id=4321,
            isolated=True,system_site_packages=False,imdsv2_verified=True,credential_source='AWS IMDSv2')
        self.google=google
        self.runtime=types.SimpleNamespace(**runtime.__dict__)
        self.runtime.validate=self.client.validate
        self.runtime.inspect_runtime=Mock(return_value=dict(self.client.validate.return_value))
        self.ns=load('services/google_route_connection.py',dict(frappe=self.frappe,google=self.google,runtime=self.runtime,profiles=profiles,model=model,
            get_job=lambda key:self.jobs.get((self.frappe.local.site,key)),dt=dt,hashlib=hashlib,re=re,
            version=lambda name:'1.29.0-fixture',PackageNotFoundError=PackageNotFoundError,
            socket=Row(gethostname=lambda:'test-queue-worker'),os=Row(getpid=lambda:1234)))
        rq=types.ModuleType('rq');rq.get_current_job=lambda:self.active
        item=patch.dict(sys.modules,{'rq':rq});item.start();self.addCleanup(item.stop)
        self.check_id='dev-probe-20261129-1'
    def only_for(self,roles):
        if not self.roles.intersection(roles):raise PermissionError('Native role denied')
    def throw(self,message,exc=ValueError):raise exc(message)
    def enqueue(self,method,queue='default',timeout=None,event=None,is_async=True,job_name=None,now=False,
                enqueue_after_commit=False,*,on_success=None,on_failure=None,at_front=False,job_id=None,
                deduplicate=False,**kwargs):
        # Public v15.69.2 enqueue signature: result_ttl is NOT a native queue argument.
        self.assertEqual(method,self.ns['METHOD']);self.assertEqual(queue,'short');self.assertEqual(timeout,90)
        self.assertTrue(is_async);self.assertFalse(now);self.assertFalse(enqueue_after_commit);self.assertTrue(deduplicate)
        self.enqueued.append((job_id,kwargs))
        self.jobs[(self.frappe.local.site,job_id)]=self.Job(job_id,method,kwargs)
    def enqueue_check(self,value=None):return self.ns['enqueue_check'](value or self.check_id)
    def read(self,value=None):return self.ns['get_check'](value or self.check_id)
    def job(self):return self.jobs[(self.frappe.local.site,self.ns['_job_id'](self.check_id))]
    def run_worker(self):
        job=self.job();self.active=job;job.state='started'
        self.frappe.local.job=Row(method=self.ns['METHOD'])
        job.result=self.ns['_run_check'](**job.kwargs['kwargs']);job.state='finished';self.active=None
        return job.result
    def test_queue_uses_only_identity_metadata_and_actual_worker_returns_safe_result(self):
        before=self.path.read_bytes()
        receipt=self.enqueue_check();self.assertEqual(receipt['state'],'Queued')
        values=self.enqueued[0][1]
        self.assertEqual(set(values),{'check_id','requested_by','configuration_fingerprint'})
        self.assertNotIn('credential_source',json.dumps(values));self.assertNotIn(str(self.path),json.dumps(values))
        self.assertEqual(self.read()['state'],'Queued')
        self.job().state='started';self.assertEqual(self.read()['state'],'Running')
        result=self.run_worker();self.assertEqual(result['state'],'Passed')
        self.assertEqual(result['worker'],'test-queue-worker');self.assertEqual(result['queue'],'bench-short')
        self.assertEqual(result['worker_google_auth_version'],'1.29.0-fixture')
        self.assertEqual(result['google_auth_version'],runtime.GOOGLE_AUTH_VERSION)
        self.assertTrue(result['imdsv2_verified'])
        self.assertEqual(result['service_account'],'cfg-route-worker@cfg-route-test.iam.gserviceaccount.com')
        self.assertEqual(self.read()['state'],'Passed');self.assertFalse(self.read()['live_trip_acceptance'])
        request=self.client.validate.call_args.args[1]
        body=google.build_request(request)
        self.assertEqual(body['solvingMode'],'VALIDATE_ONLY')
        self.assertIn('+08:00',body['model']['globalStartTime'])
        self.assertEqual(body['model']['vehicles'][0]['costPerKilometer'],1)
        self.assertEqual(len(body['model']['shipments']),2)
        for forbidden in ('routes','visits','startTime','travelDistanceMeters','token','credentials'):
            self.assertNotIn(forbidden,json.dumps(result))
        self.assertEqual(self.path.read_bytes(),before)
        self.frappe.get_doc.assert_not_called();self.frappe.db.sql.assert_not_called()
    def test_duplicate_queued_and_finished_requests_never_resubmit(self):
        first=self.enqueue_check();self.assertEqual(self.enqueue_check(),first)
        self.assertEqual(len(self.enqueued),1)
        self.run_worker();original=self.read();self.assertEqual(self.enqueue_check(),original)
        self.assertEqual(len(self.enqueued),1);self.client.validate.assert_called_once()
    def test_concurrent_duplicate_clicks_share_the_native_enqueue_lock(self):
        with ThreadPoolExecutor(max_workers=2) as executor:
            results=list(executor.map(lambda _:self.enqueue_check(),range(2)))
        self.assertEqual(results[0],results[1]);self.assertEqual(len(self.enqueued),1)
    def test_failed_probe_replay_retains_original_outcome_and_needs_a_new_id(self):
        self.client.validate.side_effect=google.RouteOptimizationError('PERMISSION')
        self.enqueue_check();result=self.run_worker();self.assertEqual(result['code'],'PERMISSION')
        self.assertEqual(self.enqueue_check()['code'],'PERMISSION');self.assertEqual(len(self.enqueued),1)
        self.enqueue_check('dev-probe-20261129-2');self.assertEqual(len(self.enqueued),2)
    def test_administrator_role_is_required_before_queue_or_result_access(self):
        self.roles={'Stock Manager','Sales Manager'}
        with self.assertRaises(PermissionError):self.enqueue_check()
        with self.assertRaises(PermissionError):self.read()
        self.assertEqual(self.enqueued,[]);self.client.validate.assert_not_called()
    def test_no_guest_wrong_owner_foreign_site_or_unrelated_method_job_access(self):
        self.enqueue_check();job=self.job()
        self.frappe.session.user='other-admin@example.com'
        with self.assertRaises(PermissionError):self.read()
        self.frappe.session.user='admin@example.com'
        for field,value in (('site','another.site'),('method','unrelated.method')):
            old=job.kwargs[field];job.kwargs[field]=value
            with self.assertRaises(PermissionError):self.read()
            job.kwargs[field]=old
    def test_invalid_ids_and_migration_cannot_enqueue_or_run_synchronously(self):
        for value in ('short','x'*65,'bad spaces in request','../../unrelated-job-id'):
            with self.assertRaises(ValueError):self.ns['enqueue_check'](value)
        self.frappe.local.flags.in_migrate=True
        with self.assertRaisesRegex(ValueError,'after migration'):self.enqueue_check()
        self.assertEqual(self.enqueued,[])
    def test_default_off_or_bad_configuration_does_not_enqueue(self):
        self.frappe.conf.clear()
        with self.assertRaisesRegex(ValueError,'Enable'):self.enqueue_check()
        self.assertEqual(self.enqueued,[])
    def test_worker_rechecks_revoked_authority_and_configuration_before_network(self):
        self.enqueue_check();self.roles.clear()
        self.assertEqual(self.run_worker()['code'],'AUTHORITY');self.client.validate.assert_not_called()
        self.roles.add('System Manager')
        self.job().kwargs['kwargs']['requested_by']='someone-else'
        self.assertEqual(self.run_worker()['code'],'AUTHORITY');self.client.validate.assert_not_called()
    def test_worker_rechecks_disabled_or_changed_credentials_before_network(self):
        self.enqueue_check();self.frappe.conf['cfg_google_route_probe_enabled']=0
        self.assertEqual(self.run_worker()['code'],'DISABLED');self.client.validate.assert_not_called()
        self.frappe.conf['cfg_google_route_probe_enabled']=1
        info=credential_info();info['audience']=info['audience'].replace('aws-test','aws-other')
        self.path.write_text(json.dumps(info))
        self.assertEqual(self.run_worker()['code'],'CONFIGURATION_CHANGED');self.client.validate.assert_not_called()
    def test_direct_bench_call_without_actual_rq_worker_context_cannot_contact_google(self):
        self.enqueue_check()
        result=self.ns['_run_check'](**self.job().kwargs['kwargs'])
        self.assertEqual(result['code'],'WORKER_REQUIRED');self.client.validate.assert_not_called()
    def test_fake_or_wrong_rq_context_cannot_contact_google(self):
        self.enqueue_check();self.active=self.job();self.frappe.local.job=Row(method='wrong.method')
        result=self.ns['_run_check'](**self.job().kwargs['kwargs'])
        self.assertEqual(result['code'],'WORKER_REQUIRED');self.client.validate.assert_not_called()
    def test_worker_exception_or_error_result_never_retains_secrets_or_raw_google_content(self):
        self.enqueue_check();self.client.validate.side_effect=RuntimeError('SENSITIVE SIGNED AWS TOKEN')
        result=self.run_worker();self.assertEqual(result['code'],'UNEXPECTED');self.assertNotIn('SENSITIVE',json.dumps(result))
        self.job().result={'state':'Passed','token':'SENSITIVE'}
        self.assertEqual(self.read()['code'],'RESULT');self.assertNotIn('SENSITIVE',json.dumps(self.read()))
    def test_unknown_expired_stopped_or_failed_job_never_auto_enqueues(self):
        self.assertEqual(self.read()['state'],'Not Found');self.assertEqual(self.enqueued,[])
        self.enqueue_check()
        for state in ('failed','stopped','canceled'):
            self.job().state=state
            self.assertEqual(self.read()['code'],'WORKER')
        self.assertEqual(len(self.enqueued),1);self.client.validate.assert_not_called()
    def test_missing_or_shared_runtime_fails_closed_without_parent_sdk_fallback(self):
        self.frappe.conf.pop('cfg_google_route_python')
        with self.assertRaisesRegex(ValueError,'separate'):self.enqueue_check()
        self.assertEqual(self.enqueued,[]);self.client.validate.assert_not_called()
    def test_worker_fences_changed_runtime_path(self):
        self.enqueue_check()
        other=Path(self.temp.name)/'other';(other/'bin').mkdir(parents=True)
        (other/'bin/python').symlink_to(sys.executable)
        (other/'pyvenv.cfg').write_text('include-system-site-packages = false\n')
        self.frappe.conf['cfg_google_route_python']=str(other/'bin/python')
        self.assertEqual(self.run_worker()['code'],'CONFIGURATION_CHANGED')
        self.client.validate.assert_not_called()
    def test_runtime_inspection_is_authorized_read_only_and_does_not_enqueue(self):
        result=self.ns['inspect_runtime']()
        self.assertEqual(result['mode'],'INSPECT_ONLY');self.assertFalse(result['live_trip_acceptance'])
        self.assertEqual(self.enqueued,[]);self.client.validate.assert_not_called()
        self.roles.clear()
        with self.assertRaises(PermissionError):self.ns['inspect_runtime']()

    def test_existing_mock_provider_is_still_the_only_trip_setting_and_not_modified(self):
        root=Path(__file__).resolve().parents[1]
        definition=json.loads((root/'cfg_kanban/doctype/cfg_kanban_route_planner_settings/cfg_kanban_route_planner_settings.json').read_text())
        provider=next(row for row in definition['fields'] if row['fieldname']=='provider')
        self.assertEqual(provider['options'],model.PROVIDER);self.assertTrue(provider['read_only'])
        source=(root/'services/route_planner.py').read_text()
        self.assertIn('return model.mock_solve(payload)',source)
        self.assertNotIn('google_route_optimizer',source)


if __name__=='__main__':unittest.main()
