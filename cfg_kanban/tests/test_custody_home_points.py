"""Home-point reads, saved-loan location scope and independent return confirmation."""
import ast
import copy
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from cfg_kanban.tests.test_custody import Environment, Row, ValidationError, load
from cfg_kanban.tests.test_service_location_scans import functions
from cfg_kanban.tests import test_mobile_custody as mobile_tests

ROOT = Path(__file__).resolve().parents[1]
HOME_UUID = '2b891ee5-9b72-4df9-891c-09928e95b64c'


class HomePointTests(unittest.TestCase):
    def setUp(self):
        self.e = Environment(); self.addCleanup(self.e.db.commit)
        self.e.docs['CFG Kanban Card']['HOME'].update(uuid=HOME_UUID, qr_code='home-qr', location_reference='Key Drawer', location_purpose='Take & Return Home Point')
        self.e.docs[self.e.custody.ITEM]['KEY'].home_location_card = 'HOME'
        self.service = load('services/custody_home_points.py', dict(frappe=self.e.frappe,
            core=self.e.custody, access=self.e.access, model=self.e.model, now_datetime=lambda: self.e.now))
        authority = types.ModuleType('cfg_kanban.services.authority'); authority.resolve_authorities = lambda *a, **kw:dict(roles=[])
        self.patch = patch.dict(sys.modules, {authority.__name__:authority, 'cfg_kanban.services.custody_home_points':self.service})
        self.patch.start(); self.addCleanup(self.patch.stop)
        self.stock = Mock(return_value={'warehouse':'Stores'})
        self.api = functions('api/logistics.py', {'lookup_logistics_tag', '_resolve_kanban_card_scan'},
            dict(frappe=self.e.frappe, require_operator=self.e.operator, get_warehouse_operations_context=self.stock,
                get_supplier_receiving_context=Mock(return_value={'warehouse':'Receiving'}), resolve_logistics_scan=Mock(return_value=None)))

    def contents(self, employee='Aina', card='HOME'):
        return self.service.for_location(self.e.get_doc('CFG Kanban Card', card), employee)

    def test_logistics_reads_same_contents_for_qr_uuid_aim_and_card_aliases_without_writes(self):
        before=copy.deepcopy(self.e.docs); audit=copy.deepcopy(self.e.audit)
        for raw in ('home-qr', HOME_UUID, HOME_UUID.upper(), HOME_UUID.replace('-',''), ']Q3'+HOME_UUID.upper(), 'Office-QR', 'HOME',
                    'https://site.test/app/kanban-logistics?uuid='+HOME_UUID):
            with self.subTest(raw=raw):
                result=self.api['lookup_logistics_tag'](raw,'Aina')['home_point_contents']
                self.assertEqual(result['location_card'],'HOME'); self.assertEqual(result['totals'],{'Available':1})
        self.assertEqual(self.e.docs,before); self.assertEqual(self.e.audit,audit)
        self.stock.assert_not_called()

    def test_borrower_sees_status_but_not_another_holders_details_or_actions(self):
        self.e.perform('Aina','take')
        result=self.contents('Kumar'); row=result['rows'][0]
        self.assertEqual(row['availability'],'On Loan'); self.assertIsNone(row['holder_name'])
        for forbidden in ('actions','loan','scan_id','qr_payload','item','asset','hold_reason'):
            self.assertNotIn(forbidden,row)
        self.assertNotIn(self.e.docs[self.e.custody.ITEM]['KEY'].scan_id,json.dumps(result,default=str))
        self.assertEqual(self.contents('Farah')['rows'][0]['holder_name'],'Aina')
        self.assertEqual(self.contents('Aina')['rows'][0]['holder_name'],'Aina')

    def test_only_authorized_items_contribute_to_totals(self):
        self.e.add_item('PRIVATE',home_location_card='HOME',borrower_responsibility=None,borrowers=[Row(employee='Farah')],custodian_employee='Farah',custodian_responsibility=None)
        self.e.add_item('OTHER-COMPANY',company='C2',home_location_card='HOME')
        result=self.contents('Aina')
        self.assertEqual([r['item_reference'] for r in result['rows']],['KEY']); self.assertEqual(sum(result['totals'].values()),1)
        self.assertEqual(self.contents('Outsider')['rows'],[])
        with self.assertRaises(PermissionError):self.contents('OtherCompany')

    def test_same_text_home_points_are_not_matched_without_exact_card_link(self):
        self.e.add_item('UNLINKED')
        self.e.add('CFG Kanban Card','OTHER',card_type='Location Card',active=1,company='C1',location_purpose='Take & Return Home Point',location_reference='Key Drawer',card_number='OTHER')
        self.e.add_item('OTHER',home_location_card='OTHER')
        self.assertEqual([r['item_reference']for r in self.contents()['rows']],['KEY'])
        self.assertEqual(self.contents(card='OTHER')['rows'][0]['item_reference'],'OTHER')

    def test_open_loan_keeps_original_home_after_item_configuration_change(self):
        self.e.perform('Aina','take')
        self.e.add('CFG Kanban Card','OTHER',card_type='Location Card',active=1,company='C1',location_purpose='Take & Return Home Point',location_reference='Other Drawer',card_number='OTHER')
        self.e.docs[self.e.custody.ITEM]['KEY'].home_location_card='OTHER'
        self.assertEqual(self.contents()['rows'][0]['availability'],'On Loan')
        self.assertEqual(self.contents(card='OTHER')['rows'],[])
        self.e.perform('Farah','return')
        self.assertEqual(self.contents()['rows'],[])
        self.assertEqual(self.contents(card='OTHER')['rows'][0]['availability'],'Available')

    def test_reported_return_is_not_available_and_overdue_and_holds_remain_visible(self):
        self.e.perform('Aina','take'); self.e.now=self.e.now.replace(hour=11)
        self.e.perform('Aina','report_return')
        row=self.contents()['rows'][0]; self.assertEqual(row['availability'],'Awaiting Return Confirmation');self.assertTrue(row['overdue'])
        self.e.perform('Lim','damaged',reason='Broken housing')
        row=self.contents()['rows'][0];self.assertEqual(row['availability'],'Unavailable');self.assertTrue(row['overdue'])

    def test_access_and_company_restrictions_recheck_each_read(self):
        self.assertEqual(len(self.contents()['rows']),1)
        self.e.docs['CFG Kanban Operator Profile']['Aina'].responsibilities=[]
        self.assertEqual(self.contents()['rows'],[])
        self.e.allowed_companies=['C2']
        with self.assertRaises(PermissionError):self.contents('Farah')

    def test_background_read_validates_without_renewing_activity_and_rejects_foreign_or_invalid_ids(self):
        old=self.e.custody.require_operator
        self.e.custody.require_operator=Mock(side_effect=old)
        self.assertEqual(self.service.contents('HOME','Aina')['totals'],{'Available':1})
        self.e.custody.require_operator.assert_called_with('Aina',touch_activity=False)
        for value in (None,{},'', 'X'*141,'MISSING'):
            with self.assertRaises(PermissionError):self.service.contents(value,'Aina')
        self.e.allowed_companies=['C2']
        with self.assertRaises(PermissionError):self.service.contents('HOME','Aina')
        self.e.allowed_companies=[];self.e.tokens['Farah'].active=0
        with self.assertRaises(PermissionError):self.contents('Farah')

    def test_invalid_location_disabled_pilot_and_proxy_are_not_readable(self):
        for field,value in (('active',0),('blocked',1),('current_state','Inactive'),('company',None)):
            old=copy.deepcopy(self.e.docs['CFG Kanban Card']['HOME'])
            self.e.docs['CFG Kanban Card']['HOME'][field]=value
            with self.assertRaises(PermissionError):self.contents()
            self.e.docs['CFG Kanban Card']['HOME']=old
        self.e.settings['enable_take_return']=0
        with self.assertRaises(PermissionError):self.contents()
        self.e.settings['enable_take_return']=1;self.e.tokens['Aina'].development_proxy=1
        with self.assertRaises(PermissionError):self.contents()

    def test_warehouse_location_keeps_its_existing_view_and_authorized_overlay(self):
        self.e.docs['CFG Kanban Card']['HOME'].location_purpose='Warehouse Operations'
        result=self.api['lookup_logistics_tag'](HOME_UUID,'Aina')
        self.assertIn('home_point_contents',result);self.assertIn('warehouse_operations',result)
        self.stock.assert_called_once()
        result=self.api['lookup_logistics_tag'](HOME_UUID,'OtherCompany')
        self.assertNotIn('home_point_contents',result);self.assertIn('warehouse_operations',result)

    def test_ambiguous_cross_field_card_identity_is_rejected(self):
        self.e.add('CFG Kanban Card','CONFLICT',qr_code=HOME_UUID)
        with self.assertRaisesRegex(ValidationError,'more than one'):self.api['_resolve_kanban_card_scan'](HOME_UUID)

    def test_setup_home_link_is_available_for_both_shared_return_policies_and_validated(self):
        meta=json.loads((ROOT/'cfg_kanban/doctype/cfg_kanban_custody_item/cfg_kanban_custody_item.json').read_text())
        f=next(f for f in meta['fields']if f['fieldname']=='home_location_card')
        self.assertNotIn('Self-service',f['depends_on'])
        self.e.user='Administrator';self.e.frappe.session.user='Administrator'
        doc=self.e.get_doc(self.e.custody.ITEM,'KEY'); self.e.setup.validate_item(doc)
        self.e.db.commit();self.e.docs['CFG Kanban Card']['HOME'].company='C2'
        with self.assertRaisesRegex(ValidationError,'Location Card'):self.e.setup.validate_item(self.e.get_doc(self.e.custody.ITEM,'KEY'))

    def test_dedicated_home_point_uses_location_company_without_warehouse(self):
        source=ROOT/'cfg_kanban/doctype/cfg_kanban_card/cfg_kanban_card.py'
        tree=ast.parse(source.read_text());cls=next(n for n in tree.body if isinstance(n,ast.ClassDef))
        fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef)and n.name=='_validate_home_point')
        ns={'frappe':self.e.frappe};exec(compile(ast.Module(body=[fn],type_ignores=[]),str(source),'exec'),ns)
        self.e.user='Administrator';self.e.frappe.session.user='Administrator'
        doc=Row(card_type='Location Card',location_purpose='Take & Return Home Point',location_company='C1',is_new=lambda:True)
        ns['_validate_home_point'](doc);self.assertEqual(doc.company,'C1');self.assertFalse(doc.get('current_warehouse'))
        doc.location_company=None
        with self.assertRaisesRegex(ValidationError,'Location Company'):ns['_validate_home_point'](doc)
        doc.location_company='C2';doc.is_new=lambda:False;doc.get_doc_before_save=lambda:Row(company='C1')
        with self.assertRaisesRegex(ValidationError,'cannot change'):ns['_validate_home_point'](doc)


class IndependentReturnTests(unittest.TestCase):
    def setUp(self):
        self.e=Environment();self.addCleanup(self.e.db.commit)
        for employee in ('Farah','Lim'):
            self.e.docs['CFG Kanban Operator Profile'][employee].responsibilities.append(Row(responsibility='Borrowers'))
        self.e.docs[self.e.custody.ITEM]['KEY'].supervisor_can_receive=1

    def test_supervisor_cannot_receive_their_own_custodian_confirmed_return(self):
        self.e.perform('Lim','take');c=self.e.custody.context('Lim',item_name='KEY')
        self.assertFalse(c['can_receive']);self.assertFalse(c['actions']['return']);self.assertIn('Another authorized',c['return_notice'])
        before=copy.deepcopy(self.e.docs)
        with self.assertRaises(PermissionError):self.e.perform('Lim','return',handed_in_by='Aina')
        self.assertEqual(self.e.docs,before)
        self.e.perform('Lim','report_return')
        self.e.perform('Farah','return',handed_in_by='Lim')
        loan=next(iter(self.e.docs[self.e.custody.LOAN].values()))
        self.assertEqual((loan.status,loan.accepted_by),('Returned','Farah'))

    def test_named_custodian_also_needs_a_different_receiver_for_own_loan(self):
        self.e.perform('Farah','take');self.assertFalse(self.e.custody.context('Farah',item_name='KEY')['actions']['return'])
        with self.assertRaises(PermissionError):self.e.perform('Farah','return')
        self.e.perform('Lim','return');self.assertIsNone(self.e.docs[self.e.custody.ITEM]['KEY'].current_loan)

    def test_lost_found_recovery_cannot_self_confirm_or_directly_close_own_loan(self):
        self.e.perform('Lim','take');self.e.perform('Lim','damaged',reason='Needs inspection')
        with self.assertRaises(PermissionError):self.e.perform('Lim','recover',reason='Inspected',physical_verified=True,loan_disposition='Confirm Physical Return')
        loan=self.e.custody._active(self.e.custody._item('KEY'))
        with self.assertRaisesRegex(PermissionError,'Another authorized'):self.e.custody._closed(loan,self.e.get_doc('CFG Kanban Operator Profile','Lim'))
        self.e.perform('Lim','recover',reason='Repaired; still holding',physical_verified=True,loan_disposition='Keep Current Loan')
        self.e.perform('Farah','return')

    def test_self_service_supervisor_still_requires_saved_home_scan(self):
        self.e.add_item('RADIO',return_policy='Self-service Return',home_location_card='HOME',require_home_scan=1,supervisor_can_receive=1)
        self.e.perform('Lim','take',item='RADIO');c=self.e.custody.context('Lim',item_name='RADIO')
        self.assertTrue(c['actions']['return']);self.assertFalse(c['can_receive'])
        with self.assertRaises(ValidationError):self.e.perform('Lim','return',item='RADIO')
        self.e.perform('Lim','return',item='RADIO',location_scan='HOME')

    def test_accepted_assignment_cannot_be_received_by_its_own_custodian_holder(self):
        import datetime as dt
        self.e.docs['CFG Kanban Operator Profile']['Aina'].responsibilities.append(Row(responsibility='Custodians'))
        self.e.add_item('PHONE',card_type=self.e.model.ASSIGNMENT)
        self.e.perform('Farah','issue_assignment',item='PHONE',recipient='Aina',review_on=str(self.e.now+dt.timedelta(days=30)),condition_note='Working')
        pending=self.e.custody.context('Farah',item_name='PHONE')
        self.assertIsNone(pending['return_notice']);self.assertTrue(pending['actions']['clear_assignment'])
        self.e.perform('Aina','accept_assignment',item='PHONE',item_scan=self.e.docs[self.e.custody.ITEM]['PHONE'].qr_payload,physical_verified=True)
        self.assertFalse(self.e.custody.context('Aina',item_name='PHONE')['actions']['receive_assignment'])
        with self.assertRaises(PermissionError):self.e.perform('Aina','receive_assignment',item='PHONE',condition_note='Working',physical_verified=True)
        self.e.perform('Farah','receive_assignment',item='PHONE',condition_note='Working',physical_verified=True)


class MobileIndependentReturnTests(unittest.TestCase):
    setUp=mobile_tests.MobileCustodyTests.setUp
    actor_for=mobile_tests.MobileCustodyTests.actor_for
    company=mobile_tests.MobileCustodyTests.company
    invoke=mobile_tests.MobileCustodyTests.invoke
    context=mobile_tests.MobileCustodyTests.context
    perform=mobile_tests.MobileCustodyTests.perform

    def test_paired_supervisor_cannot_self_confirm_but_another_receiver_can(self):
        self.e.docs['CFG Kanban Operator Profile']['Lim'].responsibilities.append(Row(responsibility='Borrowers'))
        self.e.docs[self.e.custody.ITEM]['KEY'].supervisor_can_receive=1
        supervisor=self.actor_for('Lim')
        first,_=self.perform('take',actor=supervisor)
        self.assertFalse(first['current']['actions']['return'])
        self.assertIn('Another authorized',first['current']['return_notice'])
        before=copy.deepcopy(self.e.docs)
        with self.assertRaises(PermissionError):self.perform('return',actor=supervisor,request='SELF-RETURN-00001',basis=first['current'])
        self.assertEqual(self.e.docs,before)
        result,_=self.perform('return',actor=self.actor_for('Farah'),request='OTHER-RETURN-00001')
        self.assertEqual(result['receipt']['loan_status'],'Returned')


if __name__=='__main__':unittest.main()
