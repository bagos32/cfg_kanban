"""Task voice policy/worker tests; no real ERPNext or S3 records are used."""
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
import wave
from unittest.mock import patch

from cfg_kanban.tests.test_adhoc_tasks import AdHocFixture, Doc
from cfg_kanban.tests.test_vehicle_overview import Row, load
from cfg_kanban.integrations import task_voice_runtime as runtime

ROOT = Path(__file__).resolve().parents[1]


class Missing(Exception):
    response={'Error':{'Code':'404'}}


class StorageError(Exception):
    def __init__(self, code, operation='HeadObject'):
        self.response={'Error':{'Code':code}}
        self.operation_name=operation
        super().__init__('Private storage error must not leak a URL or credentials')


class Hooks:
    def __init__(self):self.handlers={}
    def register(self,event,handler,unique_id):self.handlers[unique_id]=(event,handler)
    def unregister(self,event,unique_id):self.handlers.pop(unique_id,None)


class TestTaskVoice(AdHocFixture):
    def setUp(self):
        super().setUp()
        self.queued=[];self.objects={};self.puts=0;self.missing_head_code='404';self.put_denied=False;self.heads=[]
        self.meta=Row(events=Hooks())
        self.f.conf={'cfg_task_voice_python':'/tmp/cfg-voice-runtime/bin/python'}
        self.f.enqueue=lambda method,**kw:self.queued.append((method,kw))
        self.f.set_user=lambda user:setattr(self.f.session,'user',user)
        self.f.db.commit=lambda:None;self.f.db.rollback=lambda:None
        def db_set(doc,name,value=None,**kwargs):
            changes=name if isinstance(name,dict) else {name:value}
            doc.update(changes);self.data[doc.doctype][doc.name].update(copy.deepcopy(changes))
        p=patch.object(Doc,'db_set',db_set,create=True);p.start();self.addCleanup(p.stop)
        def insert(doc,**kw):
            if doc.doctype=='CFG Kanban Media':doc.name=doc.media_id
            return Doc.save(doc,**kw)
        p=patch.object(Doc,'insert',insert,create=True);p.start();self.addCleanup(p.stop)
        self.voice=self.module('task_voice')
        import cfg_kanban.services as package
        p=patch.object(package,'task_voice',self.voice,create=True);p.start();self.addCleanup(p.stop)
        p=patch.dict(sys.modules,{'cfg_kanban.services.task_voice':self.voice});p.start();self.addCleanup(p.stop)
        self.actual_interpreter=self.voice.runtime.interpreter
        p=patch.object(self.voice.runtime,'interpreter',lambda conf:'/separate/bin/python');p.start();self.addCleanup(p.stop)
        self.media.APP_ID='cfg_kanban';self.media._token_hash=lambda x:hashlib.sha256(x.encode()).hexdigest()
        self.media._config=lambda row=None:dict(bucket='private',region='test',environment='test',retention_class='test')
        self.media._s3_client=lambda conf:self
        self.media._get=lambda key:self.get_doc('CFG Kanban Media',key)
        self.data[self.tasks.CARD]['CARD'].update(adhoc_voice_enabled=1,adhoc_voice_seconds=45,adhoc_voice_max_mb=5)
    def head_object(self,Bucket,Key,VersionId=None):
        self.heads.append((Key,VersionId))
        if Key not in self.objects:raise StorageError(self.missing_head_code)
        if VersionId:self.assertEqual(self.objects[Key]['VersionId'],VersionId)
        return {key:value for key,value in self.objects[Key].items() if key!='Body'}
    def get_object(self,Bucket,Key,VersionId):
        row=dict(self.objects[Key]);self.assertEqual(row['VersionId'],VersionId);row['Body']=io.BytesIO(row['Body']);return row
    def put_object(self,**kw):
        request=Row(headers={})
        for event,handler in list(self.meta.events.handlers.values()):
            self.assertEqual(event,'before-sign.s3.PutObject');handler(request=request)
        self.assertEqual(request.headers.get('If-None-Match'),'*')
        self.assertNotIn('IfNoneMatch',kw)  # older SDK input-model compatibility
        if self.put_denied:raise StorageError('AccessDenied','PutObject')
        if kw['Key'] in self.objects:raise StorageError('PreconditionFailed','PutObject')
        self.puts+=1;self.objects[kw['Key']]=dict(Body=kw['Body'],Metadata=kw['Metadata'],VersionId='DERIVED-1',ETag='etag',ContentLength=len(kw['Body']),ContentType=kw['ContentType'])
        return {'VersionId':'DERIVED-1','ETag':'etag'}
    def register(self,task,employee='Sara',stage='instruction',field='brief',report=None,key=None):
        with self.transaction():result=self.voice.create_upload_url(task.name,stage,field,'clip.wav','audio/wav',32044,key or ('voice-'+field+'-'*20),employee,report)
        identity=result['media_id'];row=self.data['CFG Kanban Media'][identity]
        row.update(media_class='maintenance-evidence',app_id='cfg_kanban',environment='test',bucket='private',object_key='test/cfg-kanban/maintenance-evidence/Task/'+task.name+'/'+identity+'/clip.wav',
            created_by='terminal@example.test',retention_class='test',access_classification='internal',confirmation_token_hash=self.media._token_hash('TOKEN'),operator_session='SESSION')
        self.objects[row.object_key]=dict(Body=b'X'*32044,VersionId='SOURCE-1',ETag='etag',ContentLength=32044,ContentType='audio/wav',Metadata={'media-id':identity,'app-id':'cfg_kanban'})
        return identity
    def confirm_voice(self,task,identity,employee='Sara'):
        with self.transaction():return self.voice.confirm_upload(task.name,identity,'TOKEN',employee)
    def worker(self,identity,decode=None):
        def valid(conf,source,output,mime,**kw):
            with wave.open(str(output),'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(b'\0\0'*16000)
            return dict(playback_bytes=output.stat().st_size,source_sha256='SOURCE-HASH',playback_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),duration_seconds=1.0)
        with patch.object(self.voice.runtime,'decode',decode or valid),self.transaction():self.voice.validate_upload(identity)
    @unittest.skipUnless(os.environ.get('CFG_VOICE_TEST_PYTHON'),'Separate decoder runtime needed')
    def test_complete_worker_pipeline_uses_real_decoder_with_synthetic_s3(self):
        task=self.draft();identity=self.register(task);row=self.data['CFG Kanban Media'][identity]
        raw=io.BytesIO()
        with wave.open(raw,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(b'\0\0'*16000)
        self.objects[row.object_key]['Body']=raw.getvalue();self.f.conf['cfg_task_voice_python']=os.environ['CFG_VOICE_TEST_PYTHON']
        self.confirm_voice(task,identity)
        actual_decode=self.voice.runtime.decode
        with patch.object(self.voice.runtime,'interpreter',self.actual_interpreter):self.worker(identity,actual_decode)
        self.assertEqual(self.voice.status(task.name,identity,'Sara')['duration_seconds'],1.0)
        self.assertNotIn('av',sys.modules)

    def test_missing_object_masked_as_403_does_not_require_bucket_listing(self):
        self.missing_head_code='403'
        task=self.draft();identity=self.register(task);self.confirm_voice(task,identity)
        self.worker(identity)
        self.assertEqual(self.data['CFG Kanban Media'][identity].status,'available')
        self.assertEqual(self.puts,1);self.assertFalse(self.meta.events.handlers)
        self.assertTrue(all(version for key,version in self.heads if key.endswith('voice-playback.wav')))
    def test_true_put_denial_is_reported_as_storage_error_and_keeps_clip(self):
        task=self.draft();identity=self.register(task);self.confirm_voice(task,identity)
        self.put_denied=True;self.worker(identity)
        row=self.data['CFG Kanban Media'][identity];result=self.voice._validation(row)
        self.assertEqual(row.status,'pending');self.assertEqual(result['state'],'Retryable')
        self.assertEqual(result['code'],'STORAGE_ERROR');self.assertEqual(result['diagnostic']['operation'],'PutObject')
        self.assertEqual(result['diagnostic']['aws_code'],'AccessDenied');self.assertIn('keep the clip',result['message'])
        self.assertFalse(self.meta.events.handlers)
    def test_retry_clears_old_failure_and_does_not_requeue_from_an_old_start_time(self):
        task=self.draft();identity=self.register(task);self.confirm_voice(task,identity)
        row=self.data['CFG Kanban Media'][identity];proof=self.voice._validation(row)
        proof.update(state='Retryable',code='ACCESS_CHANGED',message='old error',started_on='2026-01-01 00:00:00',lease='old')
        row.extensions_json=json.dumps({'cfg_kanban':dict(self.voice.details(row),voice_validation=proof)})
        with self.transaction():self.voice.retry_validation(task.name,identity,'Sara')
        result=self.voice._validation(self.data['CFG Kanban Media'][identity])
        self.assertEqual(result['state'],'Queued')
        for key in ('message','code','started_on','lease'):self.assertNotIn(key,result)
        with self.transaction():self.voice.retry_validation(task.name,identity,'Sara')
        self.assertEqual(len(self.queued),2)
        self.worker(identity);self.assertEqual(self.data['CFG Kanban Media'][identity].status,'available')
    def test_existing_playback_is_reused_after_lost_response_without_overwrite(self):
        task=self.draft();identity=self.register(task);self.confirm_voice(task,identity)
        original=self.voice._conditional_put
        def lost(client,options):
            original(client,options)
            raise StorageError('RequestTimeout','PutObject')
        with patch.object(self.voice,'_conditional_put',lost):self.worker(identity)
        self.assertEqual(self.puts,1)
        with self.transaction():self.voice.retry_validation(task.name,identity,'Sara')
        self.worker(identity)
        self.assertEqual(self.puts,1);self.assertEqual(len(self.data['CFG Kanban Media']),2)
        self.assertEqual(self.data['CFG Kanban Media'][identity].status,'available')
    def test_unknown_existing_object_is_never_overwritten(self):
        task=self.draft();identity=self.register(task);self.confirm_voice(task,identity)
        row=self.data['CFG Kanban Media'][identity]
        derived=__import__('uuid').uuid5(__import__('uuid').NAMESPACE_URL,row.media_id+':'+row.version_id+':voice-v1').hex
        key=row.object_key.rsplit('/',2)[0]+'/'+derived+'/voice-playback.wav'
        self.objects[key]=dict(Body=b'original',VersionId='FOREIGN',Metadata={'sha256':'wrong'},ContentLength=8,ContentType='audio/wav')
        self.worker(identity)
        self.assertEqual(self.puts,0);self.assertEqual(self.objects[key]['Body'],b'original')
        self.assertEqual(self.data['CFG Kanban Media'][identity].status,'quarantined')
    def test_private_exception_text_is_not_exposed_in_diagnostics(self):
        error=RuntimeError('https://secret.invalid/?token=PRIVATE database password text')
        diagnostic=self.voice._diagnostic(error,'Create Playback')
        self.assertNotIn('PRIVATE',json.dumps(diagnostic))
        self.assertEqual(diagnostic['error_type'],'RuntimeError')

    def test_instruction_scope_slot_retry_and_pending_playback(self):
        task=self.draft();identity=self.register(task)
        self.assertEqual(self.register(task),identity)
        with self.assertRaisesRegex(ValueError,'One voice clip'):self.register(task,key='DIFFERENT-'+'x'*20)
        for employee in ('Ahmad','Mei','Ali','Outsider'):
            with self.subTest(employee=employee),self.assertRaises(PermissionError):self.voice.status(task.name,identity,employee)
        with self.assertRaisesRegex(ValueError,'waiting'):self.voice.view(task.name,identity,'Sara')
        with self.assertRaisesRegex(ValueError,'Finish or remove'):self.publish(task)
        self.confirm_voice(task,identity);self.confirm_voice(task,identity)
        self.assertEqual(len(self.queued),1);self.assertEqual(self.data['CFG Kanban Media'][identity].status,'pending')
    def test_worker_validates_exact_version_creates_one_playback_and_is_safe_to_retry(self):
        task=self.draft();identity=self.register(task);self.confirm_voice(task,identity);self.worker(identity)
        self.assertEqual(self.data['CFG Kanban Media'][identity].status,'available')
        self.worker(identity);self.assertEqual(self.puts,1)
        self.assertEqual(len(self.data['CFG Kanban Media']),2)
        self.assertEqual(self.voice.status(task.name,identity,'Sara')['duration_seconds'],1.0)
        self.publish(task);self.assertTrue(self.voice.view(task.name,identity,'Ahmad')['url'])
        with self.assertRaises(PermissionError):self.voice.view(task.name,identity,'Ali')
        with self.assertRaises(PermissionError):self.voice.archive(task.name,identity,'Sara')
    def test_wrong_type_over_limit_and_transient_failures_never_become_playable(self):
        for code in ('DURATION_LIMIT','AUDIO_TYPE','VOICE_PROCESS'):
            with self.subTest(code=code):
                task=self.draft(title=code);identity=self.register(task);self.confirm_voice(task,identity)
                def fail(*args,**kw):raise runtime.VoiceError(code)
                self.worker(identity,fail)
                expected='pending' if code=='VOICE_PROCESS' else 'quarantined'
                self.assertEqual(self.data['CFG Kanban Media'][identity].status,expected)
                with self.assertRaises(ValueError):self.voice.view(task.name,identity,'Sara')
                with self.assertRaises(ValueError):self.publish(task)
                with self.transaction():self.voice.archive(task.name,identity,'Sara')
    def test_progress_clip_binding_helper_reporting_and_immutable_history(self):
        task=self.act('start',self.publish(self.draft()),'Mei');report='REPORT-'+'x'*20
        identity=self.register(task,'Mei','progress','report',report);self.confirm_voice(task,identity,'Mei');self.worker(identity)
        picture=self.picture(task,'Mei','progress',report)['media_id'];self.confirm(picture)
        with self.assertRaises(PermissionError):self.act('progress',task,'Ahmad',notes='bad',event_token=report,media_ids=[picture,identity])
        self.act('progress',task,'Mei',notes='Ten ready',event_token=report,media_ids=[picture,identity])
        self.act('progress',task,'Mei',notes='Ten ready',event_token=report,media_ids=[picture,identity])
        recorded=self.get_doc(self.tasks.TASK,task.name);self.assertEqual(len(recorded.adhoc_updates),1)
        self.assertEqual(json.loads(recorded.adhoc_updates[0].media_ids),[picture,identity])
        with self.assertRaises(PermissionError):self.voice.archive(task.name,identity,'Mei')
        with self.assertRaises(PermissionError):self.act('complete',task,'Mei')
    def test_remove_replacement_and_reassignment_revoke_voice_access(self):
        task=self.draft();first=self.register(task)
        with self.transaction():self.voice.archive(task.name,first,'Sara')
        identity=self.register(task,key='replacement-'+'x'*20);self.confirm_voice(task,identity);self.worker(identity);task=self.publish(task)
        
        with self.transaction():self.tasks.reassign(task.name,'Ahmad',[],'Different helper',str(task.modified),'Sara')
        with self.assertRaises(PermissionError):self.voice.view(task.name,identity,'Mei')
    def test_helper_without_team_or_start_permission_can_record_report_and_play_voice(self):
        helper=self.data['CFG Kanban Operator Profile']['Mei'];helper.responsibilities=[];helper.can_start=0
        task=self.act('start',self.publish(self.draft()),'Ahmad');report='helper-voice-'+'x'*20
        identity=self.register(task,'Mei','progress','report',report)
        self.confirm_voice(task,identity,'Mei');self.worker(identity)
        self.assertEqual(self.voice.status(task.name,identity,'Mei')['validation_state'],'Passed')
        self.assertTrue(self.voice.view(task.name,identity,'Mei')['url'])
        task=self.act('progress',task,'Mei',notes='Ten crates ready',event_token=report,media_ids=[identity])
        self.assertEqual(task.adhoc_updates[0].employee,'Mei')
        self.assertEqual(json.loads(task.adhoc_updates[0].media_ids),[identity])
        with self.assertRaises(PermissionError):self.act('complete',task,'Mei')
        with self.transaction():self.tasks.reassign(task.name,'Ahmad',[],'Helper removed',str(task.modified),'Sara')
        with self.assertRaises(PermissionError):self.voice.view(task.name,identity,'Mei')
    def test_instruction_fields_have_independent_voice_slots_without_consuming_photo_slots(self):
        task=self.draft()
        ids=[self.register(task,field=field) for field in self.voice.FIELDS]
        self.assertEqual(len(set(ids)),4)
        with self.assertRaises(ValueError):self.register(task,field='untrusted-field')
        with self.assertRaises(ValueError):self.publish(task)
    def test_native_registry_writes_and_team_reads_are_refused(self):
        task=self.publish(self.draft());row=Row(reference_doctype=self.tasks.TASK,reference_name=task.name)
        for right in ('write','delete','create'):
            self.assertFalse(self.pictures.native_has_permission(row,right,'terminal@example.test'))
        self.assertFalse(self.pictures.native_has_permission(row,'read','terminal@example.test'))
        self.assertIsNone(self.pictures.native_has_permission(Row(reference_doctype='Other'), 'write'))

    def test_versionless_upload_and_wrong_confirmation_are_refused(self):
        task=self.draft();identity=self.register(task)
        with self.assertRaises(PermissionError):self.voice.confirm_upload(task.name,identity,'WRONG','Sara')
        self.objects[self.data['CFG Kanban Media'][identity].object_key]['VersionId']='null'
        with self.assertRaisesRegex(ValueError,'S3 version'):self.confirm_voice(task,identity)
        self.assertEqual(len(self.queued),0)
    def test_actor_revocation_during_validation_never_exposes_playback(self):
        task=self.act('start',self.publish(self.draft()),'Mei');identity=self.register(task,'Mei','progress','report','report-'+'x'*20);self.confirm_voice(task,identity,'Mei')
        def revoke(conf,source,output,mime,**kw):
            output.write_bytes(b'validated-wave')
            latest=self.get_doc(self.tasks.TASK,task.name)
            self.tasks.reassign(task.name,'Ahmad',[],'Helper changed',str(latest.modified),'Sara')
            return dict(playback_bytes=output.stat().st_size,source_sha256='source',playback_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),duration_seconds=1)
        self.worker(identity,revoke)
        self.assertEqual(self.data['CFG Kanban Media'][identity].status,'quarantined')
        children=[r for r in self.data['CFG Kanban Media'].values() if self.voice.details(r).get('voice_source')==identity]
        self.assertEqual(len(children),1);self.assertEqual(children[0].status,'pending')
        with self.assertRaises(PermissionError):self.voice.view(task.name,identity,'Mei')
        with self.assertRaises(ValueError):self.voice.view(task.name,identity,'Ahmad')

    def test_saved_policy_does_not_change_with_card_defaults(self):
        task=self.draft();self.data[self.tasks.CARD]['CARD'].adhoc_voice_seconds=10
        self.assertEqual(self.voice.policy(task)['seconds'],45)
        for field in ('seconds','maximum_bytes'):self.assertGreater(self.voice.policy(task)[field],0)
    def test_generic_upload_and_confirmation_cannot_bypass_audio_validation(self):
        service=load('services/media.py',dict(frappe=self.f,json=json,cint=int,PurePath=__import__('pathlib').PurePath))
        config=dict(allowed_mime_types={'audio/wav'},max_size=999999)
        with self.assertRaisesRegex(ValueError,'controlled Task'):service['_validate_file']('clip.wav','audio/wav',100,config)
        with self.assertRaises(ValueError):service['_validate_file']('clip.mp4','audio/wav',100,config,dict(seconds=45,maximum_bytes=1000))
        service['_validate_file']('clip.wav','audio/wav',100,config,dict(seconds=45,maximum_bytes=1000))


@unittest.skipUnless(os.environ.get('CFG_VOICE_TEST_PYTHON'),'Set CFG_VOICE_TEST_PYTHON to the separate decoder venv')
class TestActualVoiceDecoder(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory(prefix='cfg-decoder-test-');self.addCleanup(self.folder.cleanup)
        self.root=Path(self.folder.name);self.conf={'cfg_task_voice_python':os.environ['CFG_VOICE_TEST_PYTHON']}
    def wav(self,seconds=1):
        path=self.root/'input.wav'
        with wave.open(str(path),'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(b'\0\0'*int(seconds*16000))
        return path
    def test_actual_decoded_duration_and_wav_are_verified_without_bench_import(self):
        result=runtime.decode(self.conf,self.wav(),self.root/'output.wav','audio/wav',45,5*1024*1024)
        self.assertEqual(result['duration_seconds'],1.0);self.assertTrue(result['isolated']);self.assertFalse(result['system_site_packages'])
        self.assertEqual(result['decoder_version'],'19.0.2')
        with wave.open(str(self.root/'output.wav')) as w:self.assertEqual((w.getnchannels(),w.getsampwidth(),w.getframerate()),(1,2,16000))
    def test_actual_46_second_clip_is_rejected_at_45_even_with_small_file_size(self):
        with self.assertRaisesRegex(runtime.VoiceError,'DURATION_LIMIT'):runtime.decode(self.conf,self.wav(46),self.root/'out.wav','audio/wav',45,5*1024*1024)
    def test_actual_webm_ogg_and_mp4_decode_to_canonical_wav(self):
        import subprocess
        source=self.wav()
        program="""import av,sys
source,destination,kind,codec=sys.argv[1:]
with av.open(source) as incoming, av.open(destination,'w',format=kind) as outgoing:
 stream=outgoing.add_stream(codec,rate=48000);stream.layout='mono'
 resampler=av.AudioResampler(format='fltp' if codec=='aac' else 's16',layout='mono',rate=48000)
 for frame in incoming.decode(audio=0):
  for converted in resampler.resample(frame):
   for packet in stream.encode(converted):outgoing.mux(packet)
 for converted in resampler.resample(None):
  for packet in stream.encode(converted):outgoing.mux(packet)
 for packet in stream.encode(None):outgoing.mux(packet)
"""
        for suffix,kind,codec,mime in [('webm','webm','libopus','audio/webm'),('ogg','ogg','libopus','audio/ogg'),('m4a','mp4','aac','audio/mp4')]:
            with self.subTest(container=kind):
                encoded=self.root/('clip.'+suffix)
                subprocess.run([self.conf['cfg_task_voice_python'],'-I','-B','-c',program,str(source),str(encoded),kind,codec],check=True,capture_output=True,env={'PATH':os.defpath})
                result=runtime.decode(self.conf,encoded,self.root/('decoded-'+suffix+'.wav'),mime,45,999999)
                self.assertAlmostEqual(result['duration_seconds'],1.0,delta=0.1)

    def test_false_mime_malformed_and_oversize_are_rejected(self):
        for kind in ('mime','malformed','size'):
            with self.subTest(kind=kind):
                path=self.wav();mime='audio/mp4' if kind=='mime' else 'audio/wav'
                if kind=='malformed':path.write_bytes(b'RIFF invalid audio')
                with self.assertRaises(runtime.VoiceError):runtime.decode(self.conf,path,self.root/('out-'+kind+'.wav'),mime,45,10 if kind=='size' else 999999)
    def test_inspection_is_network_free_and_requires_a_separate_venv(self):
        self.assertEqual(runtime.inspect(self.conf)['decoder_version'],'19.0.2')
        with self.assertRaises(runtime.VoiceError):runtime.inspect({'cfg_task_voice_python':sys.executable})


@unittest.skipUnless(os.environ.get('CFG_S3_SDK_TEST_PYTHON'),'Set isolated older SDK interpreter for offline signing proof')
class TestVoiceSDKCompatibility(unittest.TestCase):
    def test_old_sdk_signs_the_conditional_header_and_removes_the_hook(self):
        import subprocess
        output=subprocess.check_output([os.environ['CFG_S3_SDK_TEST_PYTHON'],'-I','-B',
            str(ROOT/'tests/fixtures/task_voice_sdk_check.py'),str(ROOT/'services/task_voice.py')],
            env={'PATH':os.defpath},timeout=20,text=True)
        result=json.loads(output)
        self.assertEqual(result['sdk'],'1.28.85');self.assertTrue(result['signed_conditional_header'])
        self.assertTrue(result['success_cleanup'] and result['error_cleanup']);self.assertEqual(result['network_requests'],0)
