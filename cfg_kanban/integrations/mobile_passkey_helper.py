"""Isolated WebAuthn verifier. Public keys only; no network, AWS or ERP credentials."""
import json
import sys


def main():
    from webauthn import verify_registration_response, verify_authentication_response
    from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
    raw=sys.stdin.buffer.read(131073)
    if len(raw)>131072:raise ValueError('REQUEST_SIZE')
    data=json.loads(raw)
    options=dict(credential=data['credential'],expected_challenge=base64url_to_bytes(data['challenge']),
        expected_rp_id=data['rp_id'],expected_origin=data['origin'],require_user_verification=True)
    if data['operation']=='register':
        proof=verify_registration_response(**options)
        result=dict(credential_id=bytes_to_base64url(proof.credential_id),public_key=bytes_to_base64url(proof.credential_public_key),sign_count=proof.sign_count)
    elif data['operation']=='authenticate':
        credential=data['credential']
        if isinstance(credential,str):credential=json.loads(credential)
        if base64url_to_bytes(credential['rawId'])!=base64url_to_bytes(data['credential_id']):raise ValueError('CREDENTIAL_ID')
        handle=credential.get('response',{}).get('userHandle')
        if handle and base64url_to_bytes(handle)!=base64url_to_bytes(data['user_handle']):raise ValueError('USER_HANDLE')
        proof=verify_authentication_response(**options,credential_public_key=base64url_to_bytes(data['public_key']),credential_current_sign_count=int(data['sign_count']))
        result=dict(sign_count=proof.new_sign_count)
    else:raise ValueError('OPERATION')
    return dict(ok=True,isolated=bool(sys.flags.isolated),system_site_packages=sys.prefix==sys.base_prefix,**result)


if __name__=='__main__':
    try:print(json.dumps(main()))
    except Exception:
        print(json.dumps(dict(ok=False,code='PASSKEY_REJECTED')))
        sys.exit(1)
