"""Printed UUID/QR recognition is scoped, read-only and never a return command."""
import copy
import json
import unittest
from cfg_kanban.services import custody_scans as scans
from cfg_kanban.tests.test_custody import Environment, ValidationError
from cfg_kanban.tests import test_mobile_custody as mobile_tests

HOME_UUID='2b891ee5-9b72-4df9-891c-09928e95b64c'
OTHER_UUID='7bc725f5-e860-4f8f-9e17-ae3c3c8a13ed'


class ScanParsingTests(unittest.TestCase):
    def test_location_print_formats_support_distinct_uuid_and_qr_aliases(self):
        card=dict(name='KCRD-2026-00001',card_number='OFFICE-01',uuid=HOME_UUID,qr_code='custom-home-qr')
        for raw in (card['name'],card['card_number'],HOME_UUID,HOME_UUID.upper(),HOME_UUID.replace('-',''),']Q3'+HOME_UUID,']d2'+HOME_UUID.upper(),card['qr_code'],
                'https://site.test/app/kanban-tasks#qr='+HOME_UUID,'https://site.test/app/kanban-tasks?uuid='+HOME_UUID,
                '/app/cfg-kanban-card/'+HOME_UUID,'https://site.test/app/cfg-kanban-card/'+card['name']):
            with self.subTest(raw=raw):self.assertTrue(scans.matches_card(card,raw))
        for raw in (OTHER_UUID,'OFFICE-02','CUSTOM-HOME-QR','prefix-'+HOME_UUID):
            with self.subTest(raw=raw):self.assertFalse(scans.matches_card(card,raw))
        card['qr_code']='https://site.test/app/kanban-tasks?qr=custom-home-qr'
        self.assertTrue(scans.matches_card(card,card['qr_code']))

    def test_item_namespace_and_hex_are_normalized_without_accepting_record_ids(self):
        value=scans.PREFIX+'abcdef0123456789abcdef0123456789'
        for raw in (value,value.lower(),value.upper(),']Q3'+value.upper(),' \t'+value+'\r\n'):
            self.assertEqual(scans.item_token(raw),value)
        for raw in ('KCIT-2026-00001',value.split(':')[-1],'CFG:CARD:'+HOME_UUID,'text '+value):
            self.assertIsNone(scans.item_token(raw))
        for raw in ('',None,{},'x'*2049):
            with self.assertRaises(ValueError):scans.text(raw)


class ConfirmationScanTests(unittest.TestCase):
    def setUp(self):
        self.e=Environment();self.addCleanup(self.e.db.commit)
        self.e.docs['CFG Kanban Card']['HOME'].update(uuid=HOME_UUID,qr_code='different-home-print-value')
        self.e.add_item('RADIO',return_policy='Self-service Return',require_home_scan=1,home_location_card='HOME')
        self.e.perform('Aina','take',item='RADIO')

    def scan(self,raw,**override):
        item=self.e.docs[self.e.custody.ITEM]['RADIO']
        args=dict(item_name='RADIO',action='return',expected_revision=item.state_revision,expected_loan=item.current_loan,
                  scan_value=raw,operator_session_token='Aina')
        args.update(override);return self.e.custody.scan_confirmation(**args)

    def test_uuid_scan_resolves_saved_location_without_changing_custody_or_audit(self):
        before=copy.deepcopy(self.e.docs);audit=copy.deepcopy(self.e.audit)
        for raw in (HOME_UUID,HOME_UUID.upper(),']Q3'+HOME_UUID,'/app/cfg-kanban-card/'+HOME_UUID,'HOME','Office-QR'):
            result=self.scan(raw);self.assertEqual(result,dict(kind='Location',value='HOME',item='RADIO',item_reference='RADIO'))
        self.assertEqual(self.e.docs,before);self.assertEqual(self.e.audit,audit)

    def test_item_scan_confirms_current_item_but_never_selects_another_item(self):
        qr=self.e.docs[self.e.custody.ITEM]['RADIO'].qr_payload
        self.assertEqual(self.scan(']Q3'+qr.upper())['value'],qr)
        self.assertEqual(self.scan(qr)['kind'],'Item')
        wrong=self.e.docs[self.e.custody.ITEM]['KEY'].qr_payload
        with self.assertRaisesRegex(ValidationError,'different custody item'):self.scan(wrong)
        self.assertEqual(len(self.e.docs[self.e.custody.LOAN]),1)
        self.assertEqual(self.e.docs[self.e.custody.LOAN][self.e.docs[self.e.custody.ITEM]['RADIO'].current_loan].holder,'Aina')

    def test_scan_requires_current_owner_company_action_and_exact_loan_basis(self):
        with self.assertRaises(PermissionError):self.scan(HOME_UUID,operator_session_token='Kumar')
        with self.assertRaises(PermissionError):self.scan(HOME_UUID,operator_session_token='Outsider')
        with self.assertRaises(ValidationError):self.scan(HOME_UUID,expected_revision=0)
        with self.assertRaises(ValidationError):self.scan(HOME_UUID,expected_loan='some-other-loan')
        with self.assertRaises(ValidationError):self.scan(HOME_UUID,action=[])
        self.e.allowed_companies=['C2']
        with self.assertRaises(PermissionError):self.scan(HOME_UUID)

    def test_location_must_be_exact_active_unblocked_same_company_location_card(self):
        for field,value in (('active',0),('blocked',1),('current_state','Inactive'),('company','C2'),('card_type','Task Card')):
            old=copy.deepcopy(self.e.docs['CFG Kanban Card']['HOME'])
            self.e.docs['CFG Kanban Card']['HOME'][field]=value
            with self.assertRaises(ValidationError):self.scan(HOME_UUID)
            self.e.docs['CFG Kanban Card']['HOME']=old
        with self.assertRaises(ValidationError):self.scan(OTHER_UUID)
        self.assertIsNotNone(self.e.docs[self.e.custody.ITEM]['RADIO'].current_loan)

    def test_native_return_accepts_printed_uuid_and_aim_prefix_after_read_validation(self):
        self.scan(HOME_UUID)
        self.assertIsNotNone(self.e.docs[self.e.custody.ITEM]['RADIO'].current_loan)
        result,_=self.e.perform('Aina','return',item='RADIO',location_scan=']Q3'+HOME_UUID.upper())
        self.assertEqual(result['current']['availability'],'Available')
        self.assertNotIn(HOME_UUID,json.dumps(self.e.docs[self.e.custody.EVENT],default=str))

    def test_record_id_cannot_be_exchanged_for_a_receipt_item_qr(self):
        self.e.docs[self.e.custody.ITEM]['KEY'].allow_shift_handover=1
        self.e.perform('Aina','take');self.e.perform('Aina','propose_handover',recipient='Kumar')
        item=self.e.docs[self.e.custody.ITEM]['KEY']
        with self.assertRaises(ValidationError):self.e.custody.scan_confirmation('KEY','accept_handover',item.state_revision,item.current_loan,'KEY','Kumar')
        self.assertEqual(self.e.custody.context('Kumar',item_name='KEY')['loan']['holder'],'Aina')


class MobileLocationScanTests(unittest.TestCase):
    setUp=mobile_tests.MobileCustodyTests.setUp
    actor_for=mobile_tests.MobileCustodyTests.actor_for
    company=mobile_tests.MobileCustodyTests.company
    invoke=mobile_tests.MobileCustodyTests.invoke
    context=mobile_tests.MobileCustodyTests.context
    perform=mobile_tests.MobileCustodyTests.perform

    def test_mobile_uuid_is_normalized_before_queue_and_same_return_checks_apply(self):
        self.e.docs['CFG Kanban Card']['HOME'].update(uuid=HOME_UUID,qr_code='different-home-print-value')
        self.e.add_item('RADIO',return_policy='Self-service Return',require_home_scan=1,home_location_card='HOME')
        self.perform('take',item='RADIO')
        result,args=self.perform('return',dict(location_scan=']Q3'+HOME_UUID.upper()),item='RADIO',request='RETURN-SCAN-000001')
        self.assertEqual(args['values']['location_scan'],'HOME');self.assertEqual(result['receipt']['loan_status'],'Returned')
        self.assertNotIn(HOME_UUID,json.dumps(args))

    def test_mobile_rejects_inactive_home_location_before_queue_normalization(self):
        self.e.docs['CFG Kanban Card']['HOME'].update(uuid=HOME_UUID)
        self.e.add_item('RADIO',return_policy='Self-service Return',require_home_scan=1,home_location_card='HOME')
        self.perform('take',item='RADIO');self.e.docs['CFG Kanban Card']['HOME'].blocked=1
        with self.assertRaises(ValidationError):self.perform('return',dict(location_scan=HOME_UUID),item='RADIO',request='RETURN-SCAN-000002')

    def test_original_mobile_return_receipt_survives_location_retirement_without_reposting(self):
        self.e.docs['CFG Kanban Card']['HOME'].update(uuid=HOME_UUID)
        self.e.add_item('RADIO',return_policy='Self-service Return',require_home_scan=1,home_location_card='HOME')
        self.perform('take',item='RADIO')
        first,args=self.perform('return',dict(location_scan=HOME_UUID),item='RADIO',request='RETURN-SCAN-000003')
        before=len(self.e.docs[self.e.custody.EVENT]);self.e.docs['CFG Kanban Card']['HOME'].active=0
        result=self.adapter.current_result(self.actor,'custody_perform',args,self.adapter.request_key(self.actor,'RETURN-SCAN-000003'))
        self.assertEqual(result['receipt'],first['receipt']);self.assertEqual(len(self.e.docs[self.e.custody.EVENT]),before)


if __name__=='__main__':unittest.main()
