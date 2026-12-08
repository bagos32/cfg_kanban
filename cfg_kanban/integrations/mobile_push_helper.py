"""Bounded isolated Web Push helper. Prints only public setup or fixed outcome codes."""
import base64
import importlib.util
import json
import os
from pathlib import Path
import sys
from importlib.metadata import version


def model():
    path=Path(__file__).resolve().parents[1]/'services/mobile_notification_model.py'
    spec=importlib.util.spec_from_file_location('cfg_mobile_push_policy',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def _key(path):
    from cryptography.hazmat.primitives.serialization import load_pem_private_key
    from cryptography.hazmat.primitives.asymmetric import ec
    path=Path(path)
    if (not path.is_absolute() or path.is_symlink() or not path.is_file() or path.stat().st_size>8192
            or path.stat().st_uid!=os.getuid() or path.stat().st_mode&0o077
            or path.parent.stat().st_mode&0o022):raise ValueError('PUSH_CONFIGURATION')
    key=load_pem_private_key(path.read_bytes(),password=None)
    if not isinstance(key,ec.EllipticCurvePrivateKey) or not isinstance(key.curve,ec.SECP256R1):raise ValueError('PUSH_CONFIGURATION')
    return key


def _public(key):
    from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
    return base64.urlsafe_b64encode(key.public_key().public_bytes(Encoding.X962,PublicFormat.UncompressedPoint)).rstrip(b'=').decode()


def run(message,session=None):
    from cryptography.hazmat.primitives.asymmetric import ec
    from pywebpush import webpush,WebPushException
    import requests
    policy=model();key=_key(message['key_path']);public=_public(key)
    if public!=message.get('public_key'):raise ValueError('PUSH_KEY_CHANGED')
    if message['operation']=='inspect':
        return dict(public_key=public,key_id=policy.digest(public),
            python_executable=sys.executable,python_prefix=sys.prefix,pywebpush_version=version('pywebpush'))
    value=policy.subscription(message.get('subscription'))
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),policy.decode_key(value['keys']['p256dh'],65))
    if message['operation']=='validate_subscription':return dict(valid=True)
    if message['operation']!='send':raise ValueError('INVALID_PUSH_INPUT')
    payload=policy.push_payload(message.get('notice_id'))
    class RestrictedSession(requests.Session):
        def __init__(self):super().__init__();self.trust_env=False
        def request(self,method,url,**kwargs):
            if method.upper()!='POST' or url!=value['endpoint']:raise ValueError('UNSUPPORTED_PUSH_SERVICE')
            policy.subscription(dict(value,endpoint=url));kwargs['allow_redirects']=False
            return super().request(method,url,**kwargs)
    try:
        # Use the maintained encryption/VAPID library; never hand-build encryption.
        response=webpush(subscription_info=value,data=json.dumps(payload,separators=(',',':')),
            vapid_private_key=message['key_path'],vapid_claims={'sub':message['contact']},
            ttl=300,headers={'Urgency':'normal','Topic':message['notice_id']},timeout=8,
            requests_session=session or RestrictedSession())
        code=response.status_code
    except WebPushException as error:
        code=getattr(getattr(error,'response',None),'status_code',None)
    except (requests.RequestException,OSError):code=None
    if code is not None and 200<=code<300:return dict(outcome='Accepted',code='PUSH_ACCEPTED')
    if code in (404,410):return dict(outcome='Gone',code='SUBSCRIPTION_EXPIRED')
    if code in (429,503):return dict(outcome='Retryable',code='PUSH_BUSY')
    if code is None:return dict(outcome='Unknown',code='PUSH_OUTCOME_UNKNOWN')
    return dict(outcome='Failed',code='PUSH_REJECTED')


def generate(path):
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding,PrivateFormat,NoEncryption
    path=Path(path)
    if not path.is_absolute():raise ValueError('Use an absolute key path')
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    if path.parent.stat().st_mode&0o022:raise ValueError('Private key directory must not be group/world writable')
    key=ec.generate_private_key(ec.SECP256R1());data=key.private_bytes(Encoding.PEM,PrivateFormat.PKCS8,NoEncryption())
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb')as stream:stream.write(data)
    return dict(public_key=_public(key),private_key_file_created=True)


def main():
    try:
        if len(sys.argv)==3 and sys.argv[1]=='--generate-key':result=generate(sys.argv[2])
        else:
            raw=sys.stdin.buffer.read(16385)
            if len(raw)>16384:raise ValueError()
            if not sys.flags.isolated or sys.prefix==sys.base_prefix:raise ValueError()
            result=run(json.loads(raw))
        print(json.dumps(dict(ok=True,isolated=bool(sys.flags.isolated),system_site_packages=False,**result)))
    except Exception:
        # Never echo endpoint URLs, keys, provider bodies, claims or tracebacks.
        print(json.dumps(dict(ok=False,code='PUSH_HELPER_FAILED')))
        return 1
    return 0


if __name__=='__main__':sys.exit(main())
