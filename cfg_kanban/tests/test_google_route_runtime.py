"""Isolated child-process and intercepted modern AWS SDK tests. No live HTTP or ERP."""
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from cfg_kanban.integrations import google_route_helper as helper
from cfg_kanban.integrations import google_route_optimizer as google
from cfg_kanban.integrations import google_route_runtime as runtime
from cfg_kanban.tests.test_google_route_optimizer import credential_info, payload, SDK

if SDK:
    import requests


class TestGoogleRuntime(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve();self.prefix=self.root/'venv'
        (self.prefix/'bin').mkdir(parents=True)
        (self.prefix/'bin/python').symlink_to(sys.executable)
        (self.prefix/'pyvenv.cfg').write_text('include-system-site-packages = false\n')
        self.credentials=self.root/'google.json';self.credentials.write_text(json.dumps(credential_info()))
        self.credentials.chmod(0o600)
        self.conf=dict(cfg_google_route_probe_enabled=1,cfg_google_route_project_id='cfg-route-test',
            cfg_google_route_credentials_file=str(self.credentials),cfg_google_route_python=str(self.prefix/'bin/python'))
        self.configuration=runtime.read_configuration(self.conf)
        self.script=self.root/'helper.py'
        self.runtime_info=dict(python_executable=self.configuration['python'],python_prefix=str(self.prefix),
            google_auth_version=runtime.GOOGLE_AUTH_VERSION,requests_version=runtime.REQUESTS_VERSION,
            helper_process_id=123,isolated=True,system_site_packages=False)
    def fixture(self,body):
        self.script.write_text('import json, os, sys, time\nm=json.load(sys.stdin)\n'+body+'\n')
        return patch.object(runtime,'HELPER',self.script)
    def response(self,operation='inspect'):
        return dict(protocol=runtime.PROTOCOL,ok=True,operation=operation,runtime=self.runtime_info,
            **(dict(validated=True,imdsv2_verified=True) if operation=='validate' else {}))
    def test_configuration_requires_explicit_distinct_nonshared_runtime(self):
        for value in (None,'python','relative/bin/python',sys.executable,'/missing/bin/python'):
            with self.subTest(value=value), self.assertRaises(google.RouteOptimizationError) as error:
                runtime.read_configuration(dict(self.conf,cfg_google_route_python=value))
            self.assertEqual(error.exception.code,'RUNTIME_CONFIGURATION')
        (self.prefix/'pyvenv.cfg').write_text('include-system-site-packages = true\n')
        with self.assertRaises(google.RouteOptimizationError):runtime.read_configuration(self.conf)
    def test_runtime_files_cannot_be_writable_by_other_users(self):
        for path in (self.prefix,self.prefix/'bin',self.prefix/'pyvenv.cfg'):
            before=path.stat().st_mode;path.chmod(before|0o020)
            try:
                with self.assertRaises(google.RouteOptimizationError):runtime.read_configuration(self.conf)
            finally:path.chmod(before)
    def test_configuration_fences_runtime_credential_and_application_identity(self):
        first=runtime.read_configuration(self.conf)
        self.assertNotIn('credentials',first);self.assertNotIn('private_key',json.dumps(first))
        self.credentials.write_text(json.dumps(credential_info(),indent=4))
        self.assertEqual(runtime.read_configuration(self.conf)['fingerprint'],first['fingerprint'])
        (self.prefix/'pyvenv.cfg').write_text('include-system-site-packages = false\nversion = changed\n')
        self.assertNotEqual(runtime.read_configuration(self.conf)['fingerprint'],first['fingerprint'])
        with patch.object(runtime,'REQUIREMENTS',self.credentials):
            self.assertNotEqual(runtime.read_configuration(self.conf)['fingerprint'],first['fingerprint'])
    def test_interpreter_symlink_is_preserved_to_keep_venv_discovery(self):
        self.assertEqual(self.configuration['python'],str(self.prefix/'bin/python'))
        self.assertNotEqual(self.configuration['python'],str(Path(sys.executable).resolve()))
    def test_bridge_import_never_imports_frappe_or_google_sdk(self):
        root=Path(runtime.__file__).resolve().parents[2]
        code=f"import sys;sys.path.insert(0,{str(root)!r});from cfg_kanban.integrations import google_route_runtime;print('google.auth' in sys.modules,'frappe' in sys.modules)"
        result=subprocess.run([sys.executable,'-I','-B','-c',code],capture_output=True,timeout=10,check=True)
        self.assertEqual(result.stdout.strip(),b'False False')
    def test_child_runs_fixed_isolated_command_with_clean_environment_and_bounded_json(self):
        response=self.response('validate')
        body=f"assert not any(k.startswith(('AWS_', 'GOOGLE_', 'PYTHON')) or k in ('HOME','HTTP_PROXY','HTTPS_PROXY') for k in os.environ)\nr={response!r}\nr['runtime']['helper_process_id']=os.getpid()\nprint(json.dumps(r))"
        real=subprocess.Popen
        with self.fixture(body), patch.dict(os.environ,{'AWS_ACCESS_KEY_ID':'SENSITIVE','AWS_REGION':'invalid',
                'GOOGLE_APPLICATION_CREDENTIALS':'SENSITIVE','PYTHONPATH':'/bad','HTTPS_PROXY':'http://bad'}), \
                patch.object(runtime.subprocess,'Popen',wraps=real) as popen:
            before=dict(os.environ);result=runtime.validate(self.configuration,payload())
            self.assertEqual(os.environ,before)
        self.assertEqual(popen.call_args.args[0],[self.configuration['python'],'-I','-B',str(self.script)])
        self.assertFalse(popen.call_args.kwargs.get('shell',False))
        self.assertEqual(popen.call_args.kwargs['stderr'],subprocess.DEVNULL)
        self.assertTrue(popen.call_args.kwargs['start_new_session'])
        self.assertNotEqual(result['helper_process_id'],os.getpid());self.assertTrue(result['imdsv2_verified'])
    def test_extra_model_fields_fail_before_process_or_network(self):
        source=payload();source['customer_name']='SENSITIVE'
        with patch.object(runtime.subprocess,'Popen') as popen:
            with self.assertRaises(ValueError):runtime.validate(self.configuration,source)
        popen.assert_not_called()
    def test_bad_protocol_extra_content_wrong_runtime_or_false_imdsv2_are_not_retained(self):
        mutations=[lambda r:r.update(protocol=True),lambda r:r.update(token='SENSITIVE'),
            lambda r:r.update(operation='solve'),lambda r:r.update(imdsv2_verified=False),
            lambda r:r['runtime'].update(python_prefix='/bench/env'),
            lambda r:r['runtime'].update(google_auth_version='1.29.0'),
            lambda r:r['runtime'].update(isolated=False),lambda r:r['runtime'].update(system_site_packages=True),
            lambda r:r['runtime'].update(helper_process_id=True)]
        for mutate in mutations:
            response=self.response('validate');mutate(response)
            with self.fixture(f'print(json.dumps({response!r}))'),self.assertRaises(google.RouteOptimizationError) as error:
                runtime.validate(self.configuration,payload())
            self.assertEqual(error.exception.code,'RUNTIME_PROTOCOL');self.assertNotIn('SENSITIVE',str(error.exception))
    def test_helper_errors_are_fixed_codes_without_echoing_stdout_stderr(self):
        cases=[({'protocol':1,'ok':False,'code':'AUTHENTICATION'},'AUTHENTICATION'),
            ({'protocol':1,'ok':False,'code':'SENSITIVE'},'RUNTIME_PROTOCOL')]
        for response,code in cases:
            with self.fixture(f"print('SENSITIVE',file=sys.stderr)\nprint(json.dumps({response!r}))"), \
                    self.assertRaises(google.RouteOptimizationError) as error:
                runtime.inspect_runtime(self.configuration)
            self.assertEqual(error.exception.code,code);self.assertNotIn('SENSITIVE',str(error.exception))
    def test_nonzero_exit_empty_invalid_and_oversized_output_are_safe(self):
        for body,code in [("sys.exit(1)",'RUNTIME_PROCESS'),("pass",'RUNTIME_PROTOCOL'),
                ("print('SENSITIVE')",'RUNTIME_PROTOCOL'),(f"print('x'*{runtime.MAX_OUTPUT+1})",'RUNTIME_PROTOCOL')]:
            with self.fixture(body),self.assertRaises(google.RouteOptimizationError) as error:
                runtime.inspect_runtime(self.configuration)
            self.assertEqual(error.exception.code,code)
    def test_timeout_kills_and_reaps_child(self):
        pidfile=self.root/'pid'
        with self.fixture(f"open({str(pidfile)!r},'w').write(str(os.getpid()))\ntime.sleep(30)"), \
                patch.object(runtime,'PROCESS_SECONDS',0.25), self.assertRaises(google.RouteOptimizationError) as error:
            runtime.inspect_runtime(self.configuration)
        self.assertEqual(error.exception.code,'RUNTIME_TIMEOUT')
        with self.assertRaises(ProcessLookupError):os.kill(int(pidfile.read_text()),0)
    def test_parent_input_is_bounded_before_start(self):
        with patch.object(runtime.subprocess,'Popen') as popen:
            with self.assertRaises(google.RouteOptimizationError):runtime._exchange(self.configuration['python'],{'x':'x'*runtime.MAX_INPUT})
        popen.assert_not_called()
    def test_missing_sdk_in_real_empty_venv_is_not_replaced_with_bench_sdk(self):
        prefix=self.root/'empty'
        subprocess.run([sys.executable,'-I','-B','-m','venv','--without-pip',str(prefix)],check=True,timeout=15,capture_output=True)
        configuration=runtime.read_configuration(dict(self.conf,cfg_google_route_python=str(prefix/'bin/python')))
        with self.assertRaises(google.RouteOptimizationError) as error:runtime.inspect_runtime(configuration)
        self.assertEqual(error.exception.code,'DEPENDENCY')
    def test_main_app_dependency_declaration_has_no_google_sdk_extra(self):
        text=(Path(runtime.__file__).resolve().parents[2]/'pyproject.toml').read_text()
        self.assertIn('dependencies = ["boto3>=1.28,<2"]',text)
        self.assertNotIn('google-auth',text);self.assertNotIn('google_route =',text)
    def test_real_helper_rejects_invalid_or_oversized_input_without_sdk(self):
        for raw in (b'not json',b'x'*(runtime.MAX_INPUT+1)):
            result=subprocess.run([sys.executable,'-I','-B',str(runtime.HELPER)],input=raw,
                capture_output=True,timeout=10,check=True,env=runtime._environment(sys.executable))
            self.assertEqual(json.loads(result.stdout),dict(protocol=1,ok=False,code='RUNTIME_PROTOCOL'))
            self.assertEqual(result.stderr,b'')
    def test_helper_inspection_never_loads_credentials_or_contacts_api(self):
        with patch.object(helper,'_runtime_info',return_value=self.runtime_info), \
                patch.object(google,'GoogleRouteOptimizer',side_effect=AssertionError('No network')) as client, \
                patch.object(google,'read_configuration',side_effect=AssertionError('No credential read')):
            response=helper.handle(dict(protocol=1,operation='inspect'))
        self.assertTrue(response['ok']);client.assert_not_called()
    def test_helper_rejects_solve_and_unknown_protocol_before_sdk_or_network(self):
        for message in [dict(protocol=1,operation='solve'),dict(protocol=True,operation='inspect'),
                dict(protocol=1,operation='inspect',model=payload()),[],None]:
            with patch.object(helper,'_runtime_info') as info,self.assertRaises(google.RouteOptimizationError):helper.handle(message)
            info.assert_not_called()
    def test_helper_rechecks_credential_file_and_returns_metadata_only(self):
        message=dict(protocol=1,operation='validate',project='cfg-route-test',credentials_file=str(self.credentials),
            credential_fingerprint=self.configuration['credential_fingerprint'],model=payload())
        client=Mock(imdsv2_verified=True)
        with patch.object(helper,'_runtime_info',return_value=self.runtime_info), \
                patch.object(google,'GoogleRouteOptimizer',return_value=client) as constructor:
            response=helper.handle(message)
            self.assertEqual(set(response),{'protocol','ok','operation','runtime','validated','imdsv2_verified'})
            self.assertEqual(constructor.call_args.kwargs,{'require_imdsv2':True})
            self.assertNotIn('credentials',json.dumps(response));client.validate.assert_called_once_with(message['model'])
            message['credential_fingerprint']='changed';constructor.reset_mock()
            with self.assertRaises(google.RouteOptimizationError) as error:helper.handle(message)
            self.assertEqual(error.exception.code,'CONFIGURATION_CHANGED');constructor.assert_not_called()
    @unittest.skipUnless(os.environ.get('CFG_GOOGLE_TEST_PYTHON'),'Set CFG_GOOGLE_TEST_PYTHON to the separately installed SDK venv')
    def test_real_isolated_sdk_runtime_inspection_with_no_network(self):
        configuration=runtime.read_configuration(dict(self.conf,cfg_google_route_python=os.environ['CFG_GOOGLE_TEST_PYTHON']))
        with patch.object(requests.sessions.Session,'send',side_effect=AssertionError('Parent cannot call HTTP')):
            result=runtime.inspect_runtime(configuration)
        self.assertEqual(result['google_auth_version'],runtime.GOOGLE_AUTH_VERSION)
        self.assertEqual(result['requests_version'],runtime.REQUESTS_VERSION)
        self.assertTrue(result['isolated']);self.assertFalse(result['system_site_packages'])
        self.assertNotEqual(result['helper_process_id'],os.getpid())


    @unittest.skipUnless(os.environ.get('CFG_GOOGLE_TEST_PYTHON'),'Set CFG_GOOGLE_TEST_PYTHON to the separately installed SDK venv')
    def test_queued_worker_through_actual_child_sdk_with_every_http_intercepted(self):
        from cfg_kanban.tests.test_google_route_connection import TestGoogleRouteConnection
        root=Path(runtime.__file__).resolve().parents[2]
        # The test launcher intercepts transport only. It executes the production helper
        # protocol, runtime checks, WIF loader, validation adapter and result projection.
        # No test endpoint or injectable transport is added to production code.
        self.script.write_text(f"import sys\nsys.path.insert(0,{str(root)!r})\n"
            "import requests\nfrom cfg_kanban.tests.test_google_route_runtime import TestIMDSv2SDK\n"
            "from cfg_kanban.integrations.google_route_helper import main\n"
            "case=TestIMDSv2SDK();case.setUp()\n"
            "requests.sessions.Session.send=lambda self,request,**kwargs:case.send(request,**kwargs)\nmain()\n")
        case=TestGoogleRouteConnection();case.setUp()
        try:
            case.frappe.conf['cfg_google_route_python']=os.environ['CFG_GOOGLE_TEST_PYTHON']
            case.runtime.validate=runtime.validate
            with patch.object(runtime,'HELPER',self.script):
                case.enqueue_check();result=case.run_worker();view=case.read()
            self.assertEqual(result['state'],'Passed');self.assertEqual(view['state'],'Passed')
            self.assertEqual(result['google_auth_version'],runtime.GOOGLE_AUTH_VERSION)
            self.assertEqual(result['worker_google_auth_version'],'1.29.0-fixture')
            self.assertTrue(result['imdsv2_verified']);self.assertFalse(view['live_trip_acceptance'])
            self.assertNotEqual(result['helper_process_id'],os.getpid())
            self.assertNotIn('FAKE-',json.dumps(result));self.assertNotIn('routes',result)
            case.frappe.get_doc.assert_not_called();case.frappe.db.sql.assert_not_called()
        finally:case.doCleanups()


@unittest.skipUnless(SDK,'Install the separate Google runtime requirements for intercepted SDK coverage')
class TestIMDSv2SDK(unittest.TestCase):
    def setUp(self):
        self.calls=[];self.fail_token=False
        self.client=google.GoogleRouteOptimizer(dict(project='cfg-route-test',credentials=credential_info()),require_imdsv2=True)
    def send(self,request,**kwargs):
        self.calls.append((request,kwargs))
        url=request.url;status=200
        if url==google.AWS_SOURCE['imdsv2_session_token_url']:
            body=b'FAKE-IMDS-TOKEN';status=401 if self.fail_token else 200
        elif url==google.AWS_SOURCE['region_url']:body=b'ap-southeast-1a'
        elif url==google.AWS_SOURCE['url']:body=b'FakeRole'
        elif url==google.AWS_SOURCE['url']+'/FakeRole':
            body=json.dumps(dict(AccessKeyId='FAKEACCESS',SecretAccessKey='FAKESECRET',Token='FAKESESSION')).encode()
        elif url=='https://sts.googleapis.com/v1/token':
            body=json.dumps(dict(access_token='FAKE-STS',token_type='Bearer',expires_in=3600,
                issued_token_type='urn:ietf:params:oauth:token-type:access_token')).encode()
        elif url.endswith(':generateAccessToken'):
            body=json.dumps(dict(accessToken='FAKE-GOOGLE',expireTime=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ'))).encode()
        elif url==google.ENDPOINT.format(project='cfg-route-test'):
            self.assertEqual(json.loads(request.body)['solvingMode'],'VALIDATE_ONLY');body=b'{}'
        else:raise AssertionError('Unexpected HTTP target: '+url)
        result=requests.Response();result.status_code=status;result._content=body;result._content_consumed=True;result.url=url
        return result
    def test_actual_modern_sdk_uses_token_put_and_authenticated_metadata_before_google(self):
        with patch.dict(os.environ,{},clear=True),patch.object(requests.sessions.Session,'send',side_effect=self.send):
            result=self.client.validate(payload())
        self.assertEqual(result,{'validated':True});self.assertTrue(self.client.imdsv2_verified)
        metadata=[r for r,o in self.calls if r.method=='GET']
        self.assertEqual(len(metadata),3)
        self.assertTrue(all(r.headers.get('X-aws-ec2-metadata-token') in ('FAKE-IMDS-TOKEN',b'FAKE-IMDS-TOKEN') for r in metadata))
        self.assertEqual(sum(r.method=='PUT' for r,o in self.calls),2)
        self.assertEqual(sum(r.url.startswith('https://routeoptimization.googleapis.com/') for r,o in self.calls),1)
        self.assertTrue(all(o.get('allow_redirects',False) is False for r,o in self.calls))
    def test_metadata_token_rejection_has_no_imdsv1_fallback_or_google_call(self):
        self.fail_token=True
        with patch.dict(os.environ,{},clear=True),patch.object(requests.sessions.Session,'send',side_effect=self.send), \
                self.assertRaises(google.RouteOptimizationError) as error:self.client.validate(payload())
        self.assertEqual(error.exception.code,'AUTHENTICATION');self.assertFalse(self.client.imdsv2_verified)
        self.assertTrue(all(r.method=='PUT' for r,o in self.calls))
    def test_environment_credentials_cannot_satisfy_required_imdsv2(self):
        with patch.dict(os.environ,dict(AWS_ACCESS_KEY_ID='SENSITIVE',AWS_SECRET_ACCESS_KEY='SENSITIVE',AWS_REGION='ap-southeast-1'),clear=True), \
                patch.object(requests.sessions.Session,'send',side_effect=self.send), self.assertRaises(google.RouteOptimizationError):
            self.client.validate(payload())
        self.assertEqual(self.calls,[]);self.assertFalse(self.client.imdsv2_verified)
    def test_guard_rejects_tokenless_metadata_unapproved_urls_and_auth_retries(self):
        request=Mock();guard=google._IMDSv2Transport(request,self.client.configuration)
        for url in [google.AWS_SOURCE['region_url'],google.AWS_SOURCE['url'],'http://127.0.0.1/private',
                'https://sts.googleapis.com/v1/token']:
            with self.assertRaises(google.RouteOptimizationError):guard(url=url)
        request.assert_not_called()
        guard.tokens.add(b'FAKE');guard.successful={'region','role','credentials'}
        request.return_value=Mock(status=503)
        guard(url='https://sts.googleapis.com/v1/token',method='POST')
        with self.assertRaises(google.RouteOptimizationError):guard(url='https://sts.googleapis.com/v1/token',method='POST')
        self.assertEqual(request.call_count,1)


if __name__=='__main__':unittest.main()
