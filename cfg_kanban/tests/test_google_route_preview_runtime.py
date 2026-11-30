"""Preview pipe/SDK checks; every AWS and Google HTTP request is intercepted."""
import copy
import json
import os
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from cfg_kanban.integrations import google_route_helper as helper
from cfg_kanban.integrations import google_route_optimizer as google
from cfg_kanban.integrations import google_route_runtime as runtime
from cfg_kanban.services import route_planner_model as model
from cfg_kanban.tests import test_google_route_runtime as fixtures
from cfg_kanban.tests.test_google_route_optimizer import payload


class TestPreviewRuntime(unittest.TestCase):
    def setUp(self):
        self.h=fixtures.TestGoogleRuntime();self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.source=payload();self.proposal=model.mock_solve(self.source)
        self.message=dict(protocol=runtime.PROTOCOL,operation='preview',project='cfg-route-test',
            credentials_file=str(self.h.credentials),credential_fingerprint=self.h.configuration['credential_fingerprint'],model=self.source)
    def response(self):
        return dict(protocol=runtime.PROTOCOL,ok=True,operation='preview',runtime=self.h.runtime_info,
            proposal=copy.deepcopy(self.proposal),imdsv2_verified=True)
    def test_helper_preview_uses_one_solve_and_the_same_imdsv2_boundary(self):
        client=Mock(imdsv2_verified=True);client.solve.return_value=self.proposal
        with patch.object(helper,'_runtime_info',return_value=self.h.runtime_info), \
                patch.object(google,'GoogleRouteOptimizer',return_value=client) as constructor:
            response=helper.handle(self.message)
        self.assertEqual(response,self.response());self.assertEqual(constructor.call_args.kwargs,dict(require_imdsv2=True))
        client.solve.assert_called_once_with(self.source);client.validate.assert_not_called()
    def test_bridge_revalidates_proposal_and_refuses_extra_or_invalid_content(self):
        with patch.object(runtime,'_exchange',return_value=self.response()) as exchange:
            result=runtime.preview(self.h.configuration,self.source)
        self.assertEqual(result['proposal'],self.proposal)
        self.assertEqual(exchange.call_args.args[1]['operation'],'preview')
        for mutate in (lambda r:r.update(imdsv2_verified=False),lambda r:r.update(raw_response='SENSITIVE'),
                lambda r:r['proposal'].update(metrics='SENSITIVE'),lambda r:r['proposal']['visits'].pop(),
                lambda r:r['proposal']['visits'][0].update(shipment_label='UNKNOWN')):
            response=self.response();mutate(response)
            with patch.object(runtime,'_exchange',return_value=response),self.assertRaises(google.RouteOptimizationError):
                runtime.preview(self.h.configuration,self.source)
    def test_helper_does_not_downgrade_safe_google_error_codes_or_false_imdsv2(self):
        client=Mock(imdsv2_verified=True);client.solve.side_effect=google.RouteOptimizationError('QUOTA')
        with patch.object(helper,'_runtime_info',return_value=self.h.runtime_info),patch.object(google,'GoogleRouteOptimizer',return_value=client):
            with self.assertRaises(google.RouteOptimizationError) as exc:helper.handle(self.message)
            self.assertEqual(exc.exception.code,'QUOTA')
            client.solve.side_effect=None;client.solve.return_value=self.proposal;client.imdsv2_verified=False
            with self.assertRaises(google.RouteOptimizationError) as exc:helper.handle(self.message)
            self.assertEqual(exc.exception.code,'AUTHENTICATION')
    def test_private_fields_or_unreviewed_operations_fail_before_network(self):
        source=copy.deepcopy(self.source);source['customer']='SENSITIVE'
        with patch.object(runtime,'_exchange') as exchange,self.assertRaises(ValueError):runtime.preview(self.h.configuration,source)
        exchange.assert_not_called()
        with patch.object(google,'GoogleRouteOptimizer') as client,self.assertRaises(google.RouteOptimizationError):
            helper.handle(dict(self.message,operation='accept'))
        client.assert_not_called()
    def test_road_proposal_is_revalidated_at_the_actual_helper_pipe_boundary(self):
        from cfg_kanban.tests.test_google_road_details import policy,response
        self.source['road_options']=policy();self.proposal=google.parse_response(self.source,response(self.source))
        with patch.object(runtime,'_exchange',return_value=self.response()):
            result=runtime.preview(self.h.configuration,self.source)
        self.assertEqual(len(result['proposal']['road']['legs']),3)
        bad=self.response();bad['proposal']['road']['operating_cost']['estimated_total']=0
        with patch.object(runtime,'_exchange',return_value=bad),self.assertRaises(google.RouteOptimizationError):
            runtime.preview(self.h.configuration,self.source)

    @unittest.skipUnless(os.environ.get('CFG_GOOGLE_TEST_PYTHON'),'Set CFG_GOOGLE_TEST_PYTHON to the isolated SDK venv')
    def test_real_preview_child_runs_pinned_sdk_and_all_http_is_intercepted(self):
        root=Path(runtime.__file__).resolve().parents[2]
        self.h.script.write_text(f"import sys,json\nsys.path.insert(0,{str(root)!r})\n"
            "import requests\nfrom cfg_kanban.tests.test_google_route_runtime import TestIMDSv2SDK\n"
            "from cfg_kanban.tests.test_google_route_optimizer import payload,response_for\n"
            "from cfg_kanban.integrations import google_route_optimizer as google\n"
            "from cfg_kanban.integrations.google_route_helper import main\n"
            "case=TestIMDSv2SDK();case.setUp()\n"
            "def send(session,request,**kwargs):\n"
            " if request.url==google.ENDPOINT.format(project='cfg-route-test'):\n"
            "  assert json.loads(request.body)['solvingMode']=='DEFAULT_SOLVE'\n"
            "  response=requests.Response();response.status_code=200;response._content=json.dumps(response_for(payload())).encode();response._content_consumed=True;return response\n"
            " return case.send(request,**kwargs)\n"
            "requests.sessions.Session.send=send\nmain()\n")
        configuration=runtime.read_configuration(dict(self.h.conf,cfg_google_route_python=os.environ['CFG_GOOGLE_TEST_PYTHON']))
        with patch.object(runtime,'HELPER',self.h.script):result=runtime.preview(configuration,self.source)
        self.assertEqual(result['proposal'],self.proposal);self.assertTrue(result['imdsv2_verified'])
        self.assertEqual(result['google_auth_version'],runtime.GOOGLE_AUTH_VERSION)
        self.assertEqual(result['requests_version'],runtime.REQUESTS_VERSION)
        self.assertNotEqual(result['helper_process_id'],os.getpid())
        self.assertNotIn('FAKE',json.dumps(result));self.assertNotIn('metrics',json.dumps(result))


    @unittest.skipUnless(os.environ.get('CFG_GOOGLE_TEST_PYTHON'),'Set CFG_GOOGLE_TEST_PYTHON to the isolated SDK venv')
    def test_real_road_child_uses_pinned_sdk_and_only_intercepted_http(self):
        from cfg_kanban.tests.test_google_road_details import policy
        self.source['road_options']=policy()
        root=Path(runtime.__file__).resolve().parents[2]
        self.h.script.write_text(f"import sys,json\nsys.path.insert(0,{str(root)!r})\n"
            "import requests\nfrom cfg_kanban.tests.test_google_route_runtime import TestIMDSv2SDK\n"
            "from cfg_kanban.tests.test_google_route_optimizer import payload\n"
            "from cfg_kanban.tests.test_google_road_details import policy,response\n"
            "from cfg_kanban.integrations import google_route_optimizer as google\n"
            "from cfg_kanban.integrations.google_route_helper import main\n"
            "case=TestIMDSv2SDK();case.setUp()\n"
            "def send(session,request,**kwargs):\n"
            " if request.url==google.ENDPOINT.format(project='cfg-route-test'):\n"
            "  body=json.loads(request.body);assert body['populateTransitionPolylines'] and body['considerRoadTraffic']\n"
            "  source=payload();source['road_options']=policy();result=requests.Response();result.status_code=200;result._content=json.dumps(response(source)).encode();result._content_consumed=True;return result\n"
            " return case.send(request,**kwargs)\n"
            "requests.sessions.Session.send=send\nmain()\n")
        configuration=runtime.read_configuration(dict(self.h.conf,cfg_google_route_python=os.environ['CFG_GOOGLE_TEST_PYTHON']))
        with patch.object(runtime,'HELPER',self.h.script):result=runtime.preview(configuration,self.source)
        self.assertEqual(result['proposal']['road']['operating_cost']['estimated_total'],73)
        self.assertEqual(len(result['proposal']['road']['legs']),3);self.assertTrue(result['imdsv2_verified'])
        self.assertNotIn('FAKE',json.dumps(result))


if __name__=='__main__':unittest.main()
