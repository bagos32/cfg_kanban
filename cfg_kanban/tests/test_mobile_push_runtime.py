"""Real isolated sender/key/encryption tests; fake HTTP session, no push request."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from cfg_kanban.integrations import mobile_push_runtime as runtime

PYTHON=os.environ.get('CFG_MOBILE_PUSH_TEST_PYTHON')
HELPER=Path(runtime.HELPER)


@unittest.skipUnless(PYTHON,'Set CFG_MOBILE_PUSH_TEST_PYTHON to a separate pywebpush test venv')
class PushRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='cfg-push-contract-');self.addCleanup(self.temp.cleanup)
        self.key=Path(self.temp.name)/'signing.pem'
        self.generated=self.command([str(HELPER),'--generate-key',str(self.key)])
        self.conf=dict(cfg_mobile_push_python=PYTHON,cfg_mobile_push_private_key=str(self.key),cfg_mobile_push_public_key=self.generated['public_key'],cfg_mobile_push_contact='mailto:admin@example.invalid')
    def command(self,args,input=None):
        r=subprocess.run([PYTHON,'-I','-B',*args],input=input,text=True,capture_output=True,timeout=20)
        self.assertEqual(r.returncode,0,r.stderr+r.stdout);return json.loads(r.stdout)
    def test_key_permissions_public_inspection_and_bench_environment_unchanged(self):
        self.assertEqual(self.key.stat().st_mode&0o777,0o600)
        r=runtime.inspect(self.conf);self.assertTrue(r['isolated']);self.assertFalse(r['system_site_packages']);self.assertEqual(r['python_executable'],PYTHON)
        self.assertEqual(r['public_key'],self.generated['public_key']);self.assertNotIn('PRIVATE',json.dumps(r))
    def test_wrong_key_unsafe_permissions_bad_contact_and_invalid_curve_rejected(self):
        self.key.chmod(0o644)
        with self.assertRaises(runtime.PushError):runtime.inspect(self.conf)
        self.key.chmod(0o600)
        with self.assertRaises(runtime.PushError):runtime.configuration(dict(self.conf,cfg_mobile_push_contact='https://169.254.169.254'))
        with self.assertRaises(runtime.PushError):runtime.inspect(dict(self.conf,cfg_mobile_push_public_key='B'+'A'*86))
        sub=dict(endpoint='https://fcm.googleapis.com/fcm/send/opaque',keys=dict(p256dh='B'+'A'*86,auth='YWFhYWFhYWFhYWFhYWFhYQ'))
        with self.assertRaises(runtime.PushError):runtime.validate_subscription(self.conf,sub)
    def test_actual_sdk_encrypts_only_generic_payload_and_classifies_provider_outcomes(self):
        script=r'''
import base64,importlib.util,json,sys
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
import http_ece,requests
spec=importlib.util.spec_from_file_location('helper',sys.argv[1]);h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)
key=ec.generate_private_key(ec.SECP256R1());auth=b'x'*16
b64=lambda v:base64.urlsafe_b64encode(v).rstrip(b'=').decode()
sub=dict(endpoint='https://fcm.googleapis.com/fcm/send/opaque',keys=dict(p256dh=b64(key.public_key().public_bytes(Encoding.X962,PublicFormat.UncompressedPoint)),auth=b64(auth)))
message=json.loads(sys.stdin.read());message.update(operation='send',subscription=sub,notice_id='a'*32)
class Fake:
 def __init__(self,code):self.code=code;self.calls=[]
 def post(self,url,**kwargs):
  self.calls.append((url,kwargs));response=requests.Response();response.status_code=self.code;response._content=b'';return response
outcomes=[];payload=None
for code in [201,404,410,429,503,400]:
 session=Fake(code);result=h.run(message,session);outcomes.append(result['outcome'])
 assert len(session.calls)==1
 url,args=session.calls[0];assert url==sub['endpoint'] and args['timeout']==8
 assert str(args['headers']['ttl'])=='300' or str(args['headers'].get('TTL'))=='300'
 if code==201:payload=json.loads(http_ece.decrypt(args['data'],private_key=key,auth_secret=auth,version='aes128gcm'))
# Exercise actual RestrictedSession; a redirect must never forward encrypted
# subscription material to a second host. Replace only the transport primitive.
seen=[]
def request(self,method,url,**kwargs):
 seen.append(kwargs.get('allow_redirects'));r=requests.Response();r.status_code=302;r._content=b'';return r
old=requests.Session.request;requests.Session.request=request
try:redirect=h.run(message)
finally:requests.Session.request=old
assert seen==[False] and redirect['outcome']=='Failed'
print(json.dumps(dict(outcomes=outcomes,payload=payload,redirect_blocked=True)))
'''
        result=self.command(['-c',script,str(HELPER)],json.dumps(dict(key_path=str(self.key),public_key=self.generated['public_key'],contact='mailto:admin@example.invalid')))
        self.assertEqual(result['outcomes'],['Accepted','Gone','Gone','Retryable','Retryable','Failed'])
        self.assertEqual(result['payload'],dict(version=1,kind='cfg_task_assignment',notice_id='a'*32));self.assertTrue(result['redirect_blocked'])
    def test_helper_errors_do_not_echo_endpoint_or_key(self):
        bad=dict(operation='send',key_path=str(self.key),public_key=self.generated['public_key'],contact='mailto:admin@example.invalid',subscription={'endpoint':'https://secret.invalid/credential'},notice_id='a'*32)
        r=subprocess.run([PYTHON,'-I','-B',str(HELPER)],input=json.dumps(bad),text=True,capture_output=True,timeout=20)
        self.assertEqual(json.loads(r.stdout),dict(ok=False,code='PUSH_HELPER_FAILED'));self.assertNotIn('secret.invalid',r.stderr+r.stdout)
        self.assertNotIn(str(self.key),r.stderr+r.stdout)

if __name__=='__main__':unittest.main()
