"""Execute the pinned native v15 RedisWrapper cache methods without a Redis server."""
import ast
import os
from pathlib import Path
import pickle
import types
import unittest
from cfg_kanban.tests.test_network_display import Env, Row

ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path(os.environ.get('CFG_FRAPPE_SOURCE',str(ROOT.parents[1]/'frappe/frappe')))


class NativeDisplayCacheTests(unittest.TestCase):
    def test_waiting_request_reuses_snapshot_published_by_another_request(self):
        path=SOURCE/'redis_wrapper.py'
        if not path.exists():path=SOURCE/'utils/redis_wrapper.py'
        if not path.exists():self.skipTest('Set CFG_FRAPPE_SOURCE to native Frappe v15 sources')
        e=Env();self.addCleanup(e.close);d=e.approve()
        native=next(n for n in ast.parse(path.read_text()).body if isinstance(n,ast.ClassDef) and n.name=='RedisWrapper')
        methods=[n for n in native.body if isinstance(n,ast.FunctionDef) and n.name in ('get_value','set_value','make_key')]
        ns={'frappe':e.frappe,'pickle':pickle,'redis':types.SimpleNamespace(exceptions=types.SimpleNamespace(ConnectionError=ConnectionError))}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[ast.ClassDef(name='NativeCache',bases=[],keywords=[],body=methods,decorator_list=[])],type_ignores=[])),str(path),'exec'),ns)
        cache=ns['NativeCache']();cache.raw={};builds=[];waiters=[]
        cache.get=lambda key:cache.raw.get(key)
        cache.setex=lambda name,time,value:cache.raw.__setitem__(name,value)
        cache.set=lambda key,value:cache.raw.__setitem__(key,value)
        e.frappe.conf=Row(e.frappe.conf,db_name='test-site');e.local.cache={}
        # Simulate the owner publishing while this request waits for the build lock.
        import contextlib
        @contextlib.contextmanager
        def lock(*args,**kwargs):
            waiters.append(1);cache.set_value(args[0].removesuffix(':build'),{'created':0,'rows':[],'statistics':{},'updated_at':'now'},expires_in_sec=30)
            yield
        cache.lock=lock;e.frappe.cache=cache
        e.prod['_revalidate']=lambda *a:None
        e.prod['_build']=lambda *a:builds.append(1)
        e.prod['time']=types.SimpleNamespace(time=lambda:0)
        result=e.prod['snapshot'](d,e.profile)
        self.assertEqual(len(waiters),1);self.assertEqual(builds,[])
        self.assertTrue(all(not station['rows'] for station in result['stations']));self.assertEqual(e.local.cache,{})
        # Native default reads demonstrate the regression: a missed key stays None locally.
        self.assertIsNone(cache.get_value('control'))
        cache.set_value('control',{'now':'published'},expires_in_sec=30)
        self.assertIsNone(cache.get_value('control'))


if __name__=='__main__':unittest.main()
