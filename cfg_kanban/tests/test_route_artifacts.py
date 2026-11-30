"""Real S3 artifact lifecycle with a synthetic, versioned S3 boundary and DB doubles."""
import copy
import datetime as dt
import gzip
import hashlib
import json
import re
import types
import sys
import unittest
import uuid
from unittest.mock import Mock,patch
from cfg_kanban.tests import test_google_road_preview as fixtures
from cfg_kanban.tests.test_vehicle_overview import Row,load
from cfg_kanban.integrations import google_road_details as details


class TestRouteArtifacts(unittest.TestCase):
    def setUp(self):
        self.base=fixtures.TestRoadPreview();self.base.setUp();self.addCleanup(self.base.doCleanups)
        self.h=self.base.h;self.records={};self.objects={};self.client=Mock()
        self.config=dict(bucket='existing-evidence-bucket',region='ap-southeast-1',environment='test',kms_key_arn='existing-kms-key')
        self.media=Row(APP_PREFIX='cfg-kanban',_config=Mock(return_value=self.config),_s3_client=Mock(return_value=self.client))
        self.ns=load('services/route_artifacts.py',dict(frappe=self.h.frappe,media=self.media,planner=self.h.planner,
            details=details,dt=dt,gzip=gzip,hashlib=hashlib,json=json,re=re,uuid=uuid,now_datetime=lambda:self.h.h.clock,
            get_datetime=lambda v:dt.datetime.fromisoformat(str(v))))
        self.h.h.settings.update(google_road_storage_enabled=1,google_road_storage_reviewed=1,
            google_road_storage_review_reference='Synthetic storage review',google_road_retention_days=2)
        outer=self
        class ArtifactDoc(Row):
            def as_dict(doc):return {k:v for k,v in doc.items() if k!='flags'}
            def insert(doc,**kwargs):
                outer.controller.validate(doc);doc.name='RPA-'+str(len(outer.records)+1)
                outer.records[doc.name]=copy.deepcopy(doc.as_dict());return doc
            def save(doc,**kwargs):
                outer.controller.validate(doc);outer.records[doc.name]=copy.deepcopy(doc.as_dict());return doc
        self.controller=load('cfg_kanban/doctype/cfg_kanban_route_artifact/cfg_kanban_route_artifact.py',dict(frappe=self.h.frappe,Document=ArtifactDoc))['CFGKanbanRouteArtifact']
        old=self.h.frappe.get_doc
        def get_doc(doctype,name=None,**kwargs):
            if isinstance(doctype,dict) and doctype.get('doctype')==self.ns['DOC']:values=copy.deepcopy(doctype)
            elif doctype==self.ns['DOC']:values=copy.deepcopy(self.records[name])
            else:return old(doctype,name,**kwargs)
            result=ArtifactDoc(values);result.flags=Row();return result
        self.h.frappe.get_doc=get_doc
        self.h.frappe.get_all=lambda doctype,**kwargs:list(self.records)
        self.h.ns['artifacts']=types.SimpleNamespace(**self.ns)
        self.client.get_bucket_versioning.return_value={'Status':'Enabled'}
        def put(**kwargs):
            self.assertTrue(self.h.h.commits)
            self.assertEqual(kwargs['Bucket'],'existing-evidence-bucket');self.assertIn('/route-planning/',kwargs['Key'])
            self.assertEqual(kwargs['ServerSideEncryption'],'aws:kms');self.assertEqual(kwargs['SSEKMSKeyId'],'existing-kms-key')
            self.objects[kwargs['Key']]=kwargs['Body'];return dict(VersionId='VERSION-1')
        self.client.put_object.side_effect=put
        self.client.generate_presigned_url.return_value='https://existing-evidence-bucket.s3.ap-southeast-1.amazonaws.com/synthetic?signature=temporary'
        self.client.list_object_versions.side_effect=lambda **kwargs:dict(Versions=[dict(Key=kwargs['Prefix'],VersionId='VERSION-1'),dict(Key='test/cfg-kanban/delivery-proof-evidence/KEEP',VersionId='EVIDENCE')])
    def create(self):
        self.base.request();result=self.h.worker();self.assertEqual(result['code'],'OK')
        return self.h.panel()['history'][0]['route_artifact']
    def test_upload_reuses_bucket_encryption_and_namespace_and_keeps_only_metadata_in_erp(self):
        name=self.create();doc=self.records[name]
        self.assertEqual(doc['status'],'Available');self.assertEqual(doc['version_id'],'VERSION-1')
        self.assertEqual(doc['bucket'],'existing-evidence-bucket');self.assertNotIn('polyline',json.dumps(doc,default=str))
        saved=json.loads(gzip.decompress(self.objects[doc['object_key']]))
        self.assertEqual(saved['schema'],1);self.assertEqual(len(saved['content']['road']['legs']),3)
        self.assertNotIn('url',doc);self.client.put_object.assert_called_once()
    def test_view_returns_short_lived_versioned_direct_s3_url_without_proxying_content(self):
        name=self.create();result=self.ns['get_view'](name)
        self.assertEqual(result['expires_in'],60);self.assertNotIn('road',result)
        kwargs=self.client.generate_presigned_url.call_args.kwargs
        self.assertEqual(kwargs['Params']['VersionId'],'VERSION-1');self.assertEqual(kwargs['ExpiresIn'],60)
    def test_s3_view_errors_do_not_chain_private_sdk_exception_details(self):
        name=self.create();self.client.generate_presigned_url.side_effect=RuntimeError('SENSITIVE SDK details')
        with self.assertRaisesRegex(ValueError,'private S3 route view') as error:self.ns['get_view'](name)
        self.assertIsNone(error.exception.__context__);self.assertNotIn('SENSITIVE',str(error.exception))
    def test_a_view_link_never_outlives_the_last_fraction_of_retention(self):
        name=self.create();self.records[name]['expires_on']=self.h.h.clock+dt.timedelta(milliseconds=100)
        with self.assertRaisesRegex(ValueError,'expired'):self.ns['get_view'](name)
        self.client.generate_presigned_url.assert_not_called()
    def test_original_order_permission_is_rechecked_even_if_trip_assignments_change(self):
        name=self.create();self.h.data['Sales Order']['SO1']._denied=True
        with self.assertRaises(PermissionError):self.ns['get_view'](name)
        doc=self.h.frappe.get_doc(self.ns['DOC'],name)
        self.assertFalse(self.ns['artifact_has_permission'](doc,ptype='read'))
    def test_expiry_revocation_wrong_company_and_failed_request_block_access(self):
        name=self.create();doc=self.records[name]
        previous=doc['expires_on'];doc['expires_on']=self.h.h.clock-dt.timedelta(seconds=1)
        with self.assertRaisesRegex(ValueError,'expired'):self.ns['get_view'](name)
        doc['expires_on']=previous;self.h.h.settings.google_road_storage_reviewed=0
        with self.assertRaises(ValueError):self.ns['get_view'](name)
        self.h.h.settings.google_road_storage_reviewed=1
        request=self.h.data[self.h.ns['DOC']][doc['preview_request']];request.status='Failed'
        with self.assertRaisesRegex(ValueError,'successfully'):self.ns['get_view'](name)
    def test_completed_trip_and_completed_orders_can_reopen_historical_snapshot_only(self):
        name=self.create();trip=self.h.data[self.h.h.office.TRIP]['TRIP1'];trip.state='Closed'
        self.h.data['Sales Order']['SO1'].status='Completed';self.h.data['Sales Order']['SO2'].status='Completed'
        panel=self.h.panel();self.assertFalse(panel['ready']);self.assertEqual(panel['history'][0]['route_artifact'],name)
        self.assertEqual(self.ns['get_view'](name)['trip'],'TRIP1')
        self.assertEqual(self.h.ns['get_road_map_access']('TRIP1',artifact_name=name)['company'],'A')
    def test_disabled_storage_does_not_upload_or_change_media_settings(self):
        self.h.h.settings.google_road_storage_enabled=0
        self.base.request();self.assertEqual(self.h.worker()['code'],'OK')
        self.assertFalse(self.records);self.client.put_object.assert_not_called()
    def test_unreviewed_storage_blocks_before_queue_or_provider_call(self):
        self.h.h.settings.google_road_storage_reviewed=0
        with self.assertRaisesRegex(ValueError,'retention'):self.base.request()
        self.assertFalse(self.h.jobs);self.h.runtime.preview.assert_not_called()
    def test_upload_failure_or_unversioned_bucket_keeps_pending_audit_and_does_not_retry_google(self):
        self.client.get_bucket_versioning.return_value={}
        self.base.request();self.assertEqual(self.h.worker()['code'],'STORAGE')
        self.assertEqual(next(iter(self.records.values()))['status'],'Storage Failed')
        self.client.put_object.assert_not_called();self.h.runtime.preview.assert_called_once()
    def test_expiry_removes_all_versions_of_only_the_exact_route_key_and_keeps_metadata(self):
        name=self.create();self.h.h.clock+=dt.timedelta(days=3);self.ns['cleanup_expired']()
        self.assertEqual(self.records[name]['status'],'Expired')
        self.assertEqual(self.client.delete_object.call_args.kwargs,
            dict(Bucket='existing-evidence-bucket',Key=self.records[name]['object_key'],VersionId='VERSION-1'))
        self.assertEqual(self.client.delete_object.call_count,1)
    def test_cleanup_does_not_delete_unexpired_or_evidence_keys(self):
        name=self.create();self.ns['cleanup_expired']();self.client.delete_object.assert_not_called()
        self.records[name]['object_key']='test/cfg-kanban/delivery-proof-evidence/KEEP'
        self.h.h.clock+=dt.timedelta(days=3);self.ns['cleanup_expired']();self.client.delete_object.assert_not_called()
    def test_interrupted_deletion_is_resumable_and_s3_denial_is_visible(self):
        name=self.create();self.records[name]['status']='Deleting';self.h.h.clock+=dt.timedelta(days=3)
        self.client.delete_object.side_effect=RuntimeError('private AWS credentials must not leak')
        self.ns['cleanup_expired']();self.assertEqual(self.records[name]['status'],'Deletion Failed')
        self.assertNotIn('credentials',str(self.records))
        self.client.delete_object.side_effect=None;self.ns['cleanup_expired']();self.assertEqual(self.records[name]['status'],'Expired')
    def test_storage_probe_is_read_only_and_never_invokes_google_or_writes_an_object(self):
        self.h.h.b.roles=['System Manager']
        result=self.ns['inspect_storage']('A')
        self.assertTrue(result['ready']);self.assertEqual(result['google_requests'],0)
        self.client.put_object.assert_not_called();self.h.runtime.preview.assert_not_called()
    def test_route_only_timeouts_do_not_change_the_existing_evidence_client_defaults(self):
        ns=load('services/media.py',dict(frappe=self.h.frappe))
        sdk=types.ModuleType('boto3');sdk.client=Mock()
        configs=types.ModuleType('botocore.config');configs.Config=Mock(side_effect=lambda **kwargs:kwargs)
        with patch.dict(sys.modules,{'boto3':sdk,'botocore.config':configs}):
            ns['_s3_client'](dict(region='ap-southeast-1'))
            ordinary=sdk.client.call_args.kwargs['config'];self.assertNotIn('read_timeout',ordinary)
            ns['_s3_client'](dict(region='ap-southeast-1',route_artifact=True))
            bounded=sdk.client.call_args.kwargs['config']
            self.assertEqual(bounded['connect_timeout'],5);self.assertEqual(bounded['read_timeout'],15)
            self.assertEqual(bounded['retries']['total_max_attempts'],1)
    def test_artifacts_cannot_be_manually_rewritten_or_deleted(self):
        name=self.create();doc=self.h.frappe.get_doc(self.ns['DOC'],name)
        with self.assertRaisesRegex(ValueError,'controlled'):self.controller.validate(doc)
        with self.assertRaisesRegex(ValueError,'metadata'):self.controller.on_trash(doc)


if __name__=='__main__':unittest.main()
