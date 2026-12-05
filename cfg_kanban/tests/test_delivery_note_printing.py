"""Proof/Company/media scope with offline records; no native PDF or S3 acceptance."""
import hashlib
import json
import sys
import types
import unittest
from urllib.parse import urlencode, urlparse, parse_qs
from unittest.mock import Mock, patch

from cfg_kanban.tests.test_mobile_printing import Doc, canonical
from cfg_kanban.tests.test_vehicle_overview import Row, load


class AcknowledgementFixture:
    def setUp(self):
        self.data = {}
        self.note = self.add('Delivery Note', 'DN', company='A', customer='C', docstatus=1, is_return=0)
        self.company = self.add('Company', 'A')
        self.proof = self.add('CFG Kanban Delivery Proof', 'PROOF', delivery_note='DN',
            selling_company='A', customer='C', state='Submitted', delivery_session='SESSION',
            recipient_name='Recipient <name>', captured_on='2026-11-23 12:00:00',
            disposition='Attended', signature_count=1)
        self.delivery = self.add('CFG Kanban Delivery Session', 'SESSION', delivery_note='DN',
            delivery_proof='PROOF', selling_company='A', customer='C', state='Closed')
        self.image = self.add('CFG Kanban Media', 'MEDIA', media_id='IMAGE',
            reference_doctype='CFG Kanban Delivery Proof', reference_name='PROOF',
            media_class='delivery-proof-evidence', status='available', content_type='image/png',
            size_bytes=100, version_id='VERSION', checksum_value='HASH', confirmed_at='CONFIRMED')
        self.rows = [Row(media_id='IMAGE', evidence_kind='signature')]
        self.media = types.ModuleType('cfg_kanban.services.media')
        self.media._get = lambda name:self.image
        self.media.list_reference_media = Mock(side_effect=lambda *a:self.rows)
        self.media.create_view_url = Mock(return_value={'url':'https://private-s3.example/signed'})
        p=patch.dict(sys.modules,{self.media.__name__:self.media});p.start();self.addCleanup(p.stop)
        self.frappe = Row(get_doc=lambda dt,name:self.data[(dt,name)], get_list=self.get_list,
            throw=lambda msg,exc=ValueError:(_ for _ in ()).throw(exc(msg)), PermissionError=PermissionError)
        self.ns = load('services/delivery_note_printing.py',dict(frappe=self.frappe,
            cint=lambda x:int(x or 0),urlencode=urlencode,canonical_key=canonical,
            redirect=lambda url,code:Row(location=url,status_code=code,headers={})))
    def add(self, dt, name, **values):
        doc=Doc(doctype=dt,name=name,**values);self.data[(dt,name)]=doc;return doc
    def get_list(self, dt, filters, pluck=None, **kwargs):
        rows=[v for (kind,name),v in self.data.items() if kind==dt and all(v.get(k)==value for k,value in filters.items())]
        return [v.get(pluck) for v in rows] if pluck else rows
    def context(self):
        return self.ns['delivery_note_acknowledgement'](self.note)
    def image_args(self):
        result=parse_qs(urlparse(self.context()['signatures'][0]['src']).query)
        return {key:value[0] for key,value in result.items()}


class TestDeliveryNoteAcknowledgement(AcknowledgementFixture, unittest.TestCase):
    def test_native_context_contains_only_stable_authorized_reference_not_signed_s3_url(self):
        context=self.context();self.assertEqual(context['recipient_name'],'Recipient <name>')
        self.assertEqual(context['proof_name'],'PROOF')
        self.assertEqual(len(context['signatures']),1)
        self.assertIn('/api/method/cfg_kanban.services.delivery_note_printing.signature_image?',context['signatures'][0]['src'])
        self.assertNotIn('private-s3',json.dumps(context));self.media.create_view_url.assert_not_called()
    def test_image_redirect_reauthorizes_and_disables_redirect_caching(self):
        args=self.image_args();response=self.ns['signature_image'](**args)
        self.assertEqual(response.status_code,302);self.assertEqual(response.headers['Cache-Control'],'no-store')
        self.assertEqual(response.headers['Referrer-Policy'],'no-referrer')
        self.media.create_view_url.assert_called_once_with('IMAGE',disposition='inline')
    def test_native_note_read_print_company_proof_and_session_permissions_apply(self):
        for doc,permission in [(self.note,'read'),(self.note,'print'),(self.company,'read'),
                (self.proof,'read'),(self.delivery,'read')]:
            doc.denied={permission}
            with self.assertRaises(PermissionError):self.context()
            doc.denied=set()
        self.media.create_view_url.assert_not_called()
    def test_draft_return_and_missing_submitted_proof_do_not_invent_acknowledgement(self):
        self.note.docstatus=0;self.assertIsNone(self.context())
        self.note.docstatus=1;self.note.is_return=1;self.assertIsNone(self.context())
        self.note.is_return=0;self.proof.state='Draft';self.assertIsNone(self.context())
    def test_native_list_visibility_is_respected(self):
        self.frappe.get_list=Mock(return_value=[]);self.assertIsNone(self.context())
        self.media.list_reference_media.assert_not_called()
    def test_multiple_submitted_proofs_need_reconciliation(self):
        self.add('CFG Kanban Delivery Proof','OTHER',**{k:v for k,v in self.proof.__dict__.items() if k not in ('name','doctype')})
        with self.assertRaisesRegex(ValueError,'multiple'):self.context()
    def test_wrong_session_identity_and_company_cannot_supply_signature(self):
        for field,value in [('delivery_note','OTHER'),('delivery_proof','OTHER'),
                ('selling_company','B'),('customer','OTHER'),('state','Cancelled')]:
            original=self.delivery.get(field);setattr(self.delivery,field,value)
            with self.assertRaises(PermissionError):self.context()
            setattr(self.delivery,field,original)
    def test_foreign_archived_or_wrong_class_media_is_rejected(self):
        for field,value in [('reference_doctype','Other'),('reference_name','OTHER'),
                ('media_class','customer-return-evidence'),('status','archived')]:
            original=self.image.get(field);setattr(self.image,field,value)
            with self.assertRaises(PermissionError):self.context()
            setattr(self.image,field,original)
    def test_non_image_and_oversize_signature_cannot_be_embedded(self):
        for field,value in [('content_type','image/svg+xml'),('content_type','text/html'),
                ('size_bytes',0),('size_bytes',512*1024+1)]:
            original=self.image.get(field);setattr(self.image,field,value)
            with self.assertRaisesRegex(ValueError,'512 KB'):self.context()
            setattr(self.image,field,original)
    def test_recorded_but_unavailable_signature_fails_visibly(self):
        self.rows=[]
        with self.assertRaisesRegex(ValueError,'unavailable'):self.context()
        self.proof.signature_count=0;self.assertEqual(self.context()['signatures'],[])
    def test_old_media_version_wrong_proof_or_wrong_media_cannot_download(self):
        original=self.image_args()
        for field in ('version','proof_name','media_id'):
            args={**original,field:'OTHER'}
            with self.assertRaises(PermissionError):self.ns['signature_image'](**args)
        self.image.version_id='NEW'
        with self.assertRaises(PermissionError):self.ns['signature_image'](**original)
        self.assertNotEqual(self.image_args()['version'],original['version'])
        self.media.create_view_url.assert_not_called()
    def test_authority_is_rechecked_when_image_is_requested(self):
        args=self.image_args();self.note.denied={'print'}
        with self.assertRaises(PermissionError):self.ns['signature_image'](**args)
        self.media.create_view_url.assert_not_called()


class TestDriverSignatureView(AcknowledgementFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.operator = Doc(employee='DRIVER')
        self.trip = self.add('CFG Kanban Delivery Trip', 'TRIP', company='A', driver='DRIVER')
        self.job = self.add('CFG Kanban Mobile Print Job', 'PRINT', delivery_trip='TRIP', company='A',
            operator='DRIVER',document_type='Delivery Note',document_name='DN',status='Prepared',
            stop_key='STOP',source_modified=str(self.note.modified))
        views = types.ModuleType('cfg_kanban.services.driver_routes')
        def access(token, interactive):
            if token != 'OPERATOR':
                raise PermissionError('Operator session inactive')
            return self.operator, Doc()
        def trip(name, operator):
            if name != self.trip.name or self.trip.driver != operator.employee:
                raise PermissionError('Trip assignment changed')
            self.trip.check_permission('read')
            return self.trip
        printing = types.ModuleType('cfg_kanban.services.mobile_printing')
        def job(trip, name, operator):
            if (name != self.job.name or self.job.delivery_trip != trip.name
                    or self.job.company != trip.company or self.job.operator != operator.employee):
                raise PermissionError('Print job scope changed')
            self.job.check_permission('read')
            return self.job
        def source(trip, stop, operator, doctype, name):
            if (trip.name != 'TRIP' or stop != 'STOP' or doctype != 'Delivery Note'
                    or name != 'DN' or self.note.company != trip.company):
                raise PermissionError('Print source scope changed')
            self.note.check_permission('read')
            self.note.check_permission('print')
            return self.note
        views._access = access
        views._trip = trip
        printing._job = job
        printing._source = Mock(side_effect=source)
        printing.get_profile = Mock()
        self.printing = printing
        import cfg_kanban.services as package
        for module in (views, printing):
            p = patch.dict(sys.modules, {module.__name__:module})
            p.start(); self.addCleanup(p.stop)
            p = patch.object(package, module.__name__.rsplit('.',1)[-1], module, create=True)
            p.start(); self.addCleanup(p.stop)

    def driver_args(self):
        return dict(self.image_args(),trip_name='TRIP',print_job='PRINT',operator_session_token='OPERATOR')

    def view(self, **changes):
        return self.ns['driver_signature_view_url'](**dict(self.driver_args(),**changes))

    def test_active_exact_job_returns_ephemeral_view_without_image_proxy_or_print_preparation(self):
        result = self.view()
        self.assertEqual(result['url'],'https://private-s3.example/signed')
        self.printing._source.assert_called_once_with(self.trip,'STOP',self.operator,'Delivery Note','DN')
        self.media.create_view_url.assert_called_once_with('IMAGE',disposition='inline')
        self.assertEqual(self.job.status,'Prepared')

    def test_replaced_operator_wrong_job_or_ended_job_cannot_fetch_signature(self):
        for field, value in [('operator','OTHER'),('delivery_trip','OTHER'),('company','B'),
                ('document_type','Sales Invoice'),('document_name','OTHER'),
                ('status','Operator Confirmed'),('status','Abandoned')]:
            previous = self.job.get(field)
            setattr(self.job,field,value)
            with self.assertRaises(PermissionError):
                self.view()
            setattr(self.job,field,previous)
        self.trip.driver = 'OTHER'
        with self.assertRaises(PermissionError):
            self.view()
        self.media.create_view_url.assert_not_called()

    def test_stale_source_or_wrong_signature_version_and_proof_cannot_fetch(self):
        args = self.driver_args()
        for key in ('delivery_note','proof_name','media_id','version','operator_session_token','print_job','trip_name'):
            with self.assertRaises(PermissionError):
                self.ns['driver_signature_view_url'](**dict(args,**{key:'OTHER'}))
        self.note.modified = '2026-12-05 00:00:00'
        with self.assertRaises(PermissionError):
            self.ns['driver_signature_view_url'](**args)
        self.media.create_view_url.assert_not_called()

    def test_media_and_native_proof_access_are_required_on_every_view(self):
        args = self.driver_args()
        for doc in (self.image,self.proof,self.delivery,self.company,self.note,self.job,self.trip):
            doc.denied = {'read'}
            with self.assertRaises(PermissionError):
                self.ns['driver_signature_view_url'](**args)
            doc.denied = set()
        self.media.create_view_url.assert_not_called()


class TestDeliveryNoteItemTags(unittest.TestCase):
    def setUp(self):
        self.data = {}
        self.lookups = []
        self.note = self.add('Delivery Note', 'DN', company='A', items=[], docstatus=1)
        self.company = self.add('Company', 'A')
        self.frappe = Row(get_doc=lambda dt,name:self.data[(dt,name)],
            db=Row(get_value=self.get_value),
            throw=lambda msg,exc=ValueError:(_ for _ in ()).throw(exc(msg)))
        self.ns = load('services/delivery_note_printing.py',dict(frappe=self.frappe,cint=lambda x:int(x or 0)))
    def add(self, dt, name, **values):
        doc = Doc(doctype=dt,name=name,**values)
        self.data[(dt,name)] = doc
        return doc
    def get_value(self, dt, name, fields, as_dict=False):
        self.lookups.append((dt,name))
        doc = self.data.get((dt,name))
        return Row({f:doc.get(f) for f in fields}) if doc else None
    def item(self, name, item_code, unit=None, **values):
        row = Doc(name=name,item_code=item_code,cfg_handling_unit=unit,idx=len(self.note.items)+1,**values)
        self.note.items.append(row)
        return row
    def tags(self, doc=None):
        return self.ns['delivery_note_item_tags'](doc or self.note)
    def test_two_skus_use_visible_stock_tag_numbers_without_changing_delivered_quantities(self):
        self.item('ROW-A','A','HUT-A',qty=3,stock_uom='Nos')
        self.item('ROW-B','B','HUT-B',qty=2,stock_uom='Nos')
        self.add('CFG Kanban Handling Unit','HUT-A',item_code='A',handling_unit_id='P06516')
        self.add('CFG Kanban Handling Unit','HUT-B',item_code='B',handling_unit_id='P06520')
        self.assertEqual(self.tags(),{'ROW-A':dict(label='Stock Tag',code='P06516'),
            'ROW-B':dict(label='Stock Tag',code='P06520')})
        self.assertEqual([r.qty for r in self.note.items],[3,2])
        self.assertEqual([r.cfg_handling_unit for r in self.note.items],['HUT-A','HUT-B'])
    def test_normal_dn_user_can_print_historical_tag_without_hu_browse_or_current_stock(self):
        self.item('ROW','A','HUT')
        unit=self.add('CFG Kanban Handling Unit','HUT',item_code='A',handling_unit_id='P06516',
            current_qty=0,identity_state='Empty',inventory_company='NEW OWNER',current_warehouse='ELSEWHERE')
        unit.denied={'read','print'}
        self.assertEqual(self.tags()['ROW']['code'],'P06516')
        self.assertEqual(self.lookups,[('CFG Kanban Handling Unit','HUT')])
    def test_native_dn_read_print_and_company_permissions_are_still_required(self):
        self.item('ROW','A','HUT')
        for doc,permission in ((self.note,'read'),(self.note,'print'),(self.company,'read')):
            doc.denied={permission}
            with self.assertRaises(PermissionError):self.tags()
            doc.denied=set()
        self.assertEqual(self.lookups,[])
    def test_caller_cannot_supply_rows_in_place_of_the_saved_authorised_note(self):
        self.item('ROW','A','HUT')
        self.add('CFG Kanban Handling Unit','HUT',item_code='A',handling_unit_id='P06516')
        forged=Doc(doctype='Delivery Note',name='DN',items=[Doc(name='FOREIGN',cfg_handling_unit='FOREIGN')])
        self.assertEqual(self.tags(forged),{'ROW':dict(label='Stock Tag',code='P06516')})
        with self.assertRaisesRegex(ValueError,'requires a Delivery Note'):
            self.tags(Doc(doctype='Sales Invoice',name='DN'))
    def test_multi_sku_loose_box_uses_its_printed_pack_number_on_each_line(self):
        for suffix in ('A','B'):
            self.item('ROW-'+suffix,suffix,'HUT-'+suffix)
            self.add('CFG Kanban Handling Unit','HUT-'+suffix,item_code=suffix,
                handling_unit_id='LOOSE-LINE-'+suffix,loose_tag='KLT-2026-00001')
        self.assertEqual(self.tags(),{r.name:dict(label='Loose Tag',code='KLT-2026-00001')
            for r in self.note.items})
    def test_quantity_bin_uses_permanent_bin_number_after_its_contents_have_changed(self):
        self.item('ROW','A','FILL')
        self.add('CFG Kanban Handling Unit','FILL',item_code='A',handling_unit_id='QBIN-FILL-1',
            virtual_content=1,physical_container='BIN')
        self.add('CFG Kanban Handling Unit','BIN',handling_unit_id='LORRY-BIN-1',
            tag_kind='Reusable Container',current_qty=99,item_code='NEW PRODUCT')
        self.assertEqual(self.tags(),{'ROW':dict(label='Container',code='LORRY-BIN-1')})
    def test_untagged_native_dn_needs_no_handling_unit_lookup(self):
        self.item('ROW','A',qty=2)
        self.assertEqual(self.tags(),{});self.assertEqual(self.lookups,[])
    def test_missing_or_mismatched_tag_cannot_print_a_wrong_physical_number(self):
        self.item('ROW','A','MISSING')
        with self.assertRaisesRegex(ValueError,'row 1.*tag'):self.tags()
        self.add('CFG Kanban Handling Unit','MISSING',item_code='B',handling_unit_id='WRONG')
        with self.assertRaisesRegex(ValueError,'row 1.*tag'):self.tags()
        self.data[('CFG Kanban Handling Unit','MISSING')].item_code='A'
        self.data[('CFG Kanban Handling Unit','MISSING')].handling_unit_id=None
        with self.assertRaisesRegex(ValueError,'row 1.*printable tag code'):self.tags()
    def test_missing_quantity_bin_cannot_expose_an_internal_fill_as_a_physical_tag(self):
        self.item('ROW','A','FILL')
        self.add('CFG Kanban Handling Unit','FILL',item_code='A',handling_unit_id='QBIN-FILL-1',
            virtual_content=1,physical_container='MISSING')
        with self.assertRaisesRegex(ValueError,'printable tag code'):self.tags()


if __name__ == '__main__':unittest.main()
