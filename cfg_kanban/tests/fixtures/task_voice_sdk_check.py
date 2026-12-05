"""Offline compatibility proof: real old SDK request signing, no HTTP is sent."""
import ast
import json
from pathlib import Path
import sys
import uuid
from unittest.mock import patch

import boto3
from botocore.awsrequest import AWSResponse
from botocore.config import Config
from botocore.exceptions import ClientError

source=ast.parse(Path(sys.argv[1]).read_text())
function=next(node for node in source.body if isinstance(node,ast.FunctionDef) and node.name=='_conditional_put')
namespace={'uuid':uuid}
exec(compile(ast.Module(body=[function],type_ignores=[]),'<conditional-put>','exec'),namespace)
client=boto3.client('s3',region_name='us-east-1',endpoint_url='https://offline.invalid',
    aws_access_key_id='local-test',aws_secret_access_key='local-test',
    config=Config(signature_version='s3v4',retries={'max_attempts':0},s3={'addressing_style':'path'}))
assert 'IfNoneMatch' not in client.meta.service_model.operation_model('PutObject').input_shape.members
observed=[];fail=False
class Raw:
    def stream(self,*args,**kwargs):
        yield b'<Error><Code>PreconditionFailed</Code></Error>' if fail else b''
def send(request):
    headers={key.lower():value.decode() if isinstance(value,bytes) else value for key,value in request.headers.items()}
    observed.append(headers)
    return AWSResponse(request.url,412 if fail else 200,{'x-amz-version-id':'local-version','etag':'local-etag'},Raw())
options={'Bucket':'local-bucket','Key':'local-key','Body':b'local-synthetic-wave'}
with patch.object(client._endpoint.http_session,'send',send):
    assert namespace['_conditional_put'](client,options)['VersionId']=='local-version'
    assert observed[-1]['if-none-match']=='*'
    assert 'if-none-match' in observed[-1]['authorization'].lower()
    client.put_object(**options)
    assert 'if-none-match' not in observed[-1]
    fail=True
    try:namespace['_conditional_put'](client,options)
    except ClientError as error:assert error.response['Error']['Code']=='PreconditionFailed'
    else:raise AssertionError('412 was not propagated')
    fail=False;client.put_object(**options)
    assert 'if-none-match' not in observed[-1]
print(json.dumps({'sdk':boto3.__version__,'signed_conditional_header':True,'success_cleanup':True,'error_cleanup':True,'network_requests':0}))
