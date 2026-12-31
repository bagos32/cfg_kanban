"""Persisted certificate, field and scope evidence through the actual provider."""
import json
from datetime import timedelta
from unittest import TestCase
from unittest.mock import patch
import types

from cfg_kanban.tests.genealogy_fixture import Fixture, Row, ROLE


class TestGenealogyEvidence(TestCase):
    def setUp(self):
        self.fx=Fixture();self.addCleanup(self.fx.close);self.api=self.fx.service
    def read(self,**kwargs):return self.api.get_handling_unit_genealogy(handling_unit='HU-A',**kwargs)
    def test_certificate_set_revision_history_inputs_and_each_increment_remain_distinct(self):
        self.fx.certificates();data=self.read()
        self.assertEqual({r['status'] for r in data['certificates']},{'Issued','Superseded'})
        self.assertEqual({int(r['revision_snapshot']) for r in data['certificates']},{1,2})
        self.assertEqual(data['certificate_sets'][0]['set_code'],'PRINT-R2')
        self.assertEqual({r['status'] for r in data['certificate_runs']},{'Completed','Awaiting ERP Settlement'})
        self.assertEqual({r['status'] for r in data['certificate_inputs']},{'Consumed','Pending ERP'})
        self.assertEqual({r['evidence_level'] for r in data['certificate_outputs']},{'Recorded ERP posted output','Pending certification; not released stock'})
        self.assertEqual(len(data['certificate_reports']),2)
        self.assertEqual(data['certificate_reports'][0]['captured_fields']['printed_expiry'],'2027-01-10')
        self.assertEqual(data['certificate_reports'][0]['captured_fields']['output_serial'],'0000')
        text=json.dumps(data,default=str)
        for secret in ('PRIVATE-AUTH','PRIVATE-CAPTURE','PRIVATE-RUN-B','PRIVATE-PERSON','989898'):
            self.assertNotIn(secret,text)
        self.assertEqual(data['focus']['inherited_fields'][0]['value'],'2027-01-10')
    def test_foreign_certificate_on_readable_root_cannot_leak_in_json_or_print(self):
        self.fx.certificates()
        self.fx.put('CFG Process Certificate','FOREIGN-CERT',inventory_company='B',handling_unit='HU-A',certificate_code_snapshot='PRIVATE-CODE',status='Issued')
        self.fx.update('CFG Process Certificate Run','RUN-2',company='B',status='SECRET-STATE')
        for text in (json.dumps(self.read(),default=str),self.api.get_handling_unit_genealogy_print('HU-A')['html']):
            for secret in ('FOREIGN-CERT','PRIVATE-CODE','SECRET-STATE','PRIVATE-AUTH'):self.assertNotIn(secret,text)
    def test_certificate_reports_continue_without_losing_earlier_cycle_evidence(self):
        self.fx.certificates(extra_reports=60)
        data=self.read();self.assertEqual(len(data['certificate_reports']),50)
        page=self.read(cursor=data['pagination']['certificate_reports']['next'])
        self.assertEqual(len(page['certificate_reports']),12)
        self.assertTrue(set(r['name'] for r in data['certificate_reports']).isdisjoint(r['name'] for r in page['certificate_reports']))
        self.assertEqual(page['certificate_reports'][0]['captured_fields']['output_serial'],'0050')
    def test_modified_capture_schema_and_inherited_snapshot_are_not_trusted(self):
        self.fx.certificates();self.fx.update('CFG Process Certificate Run','RUN-1',certificate_data_schema_json='{}')
        self.fx.update('CFG Kanban Handling Unit','HU-A',inherited_certificate_data_json='{"version":1,"fields":[{"value":"FORGED"}]}')
        data=self.read();self.assertEqual(data['focus']['inherited_fields'],[])
        self.assertNotIn('captured_fields',data['certificate_reports'][0]);self.assertTrue(data['notices'])
        self.assertNotIn('FORGED',json.dumps(data,default=str))
    def test_higher_level_parent_table_is_not_bypassed_by_child_read(self):
        self.fx.production();self.fx.meta['CFG Kanban Material Trace'].get_field('lines')['permlevel']=1
        data=self.read()
        self.assertTrue(any(r['relation_type']=='Production Transformation' for r in data['relationships']) is False)
        traced=[row for row in data['relationships'] if row['relation_type']=='Settled Work Order material evidence']
        self.assertTrue(traced);self.assertTrue(all(row.get('input_qty') is None for row in traced))
    def test_operator_expiry_profile_disable_and_expired_role_mapping_reject_without_fallback(self):
        self.fx.terminal(['Stock Manager'])
        cases=[('CFG Kanban Operator Session','SESSION-A',{'expires_on':str(self.fx.now-timedelta(seconds=1))}),
            ('CFG Kanban Operator Profile','PROFILE-A',{'active':0}),
            ('User','executor',{'enabled':0}),
            ('CFG Kanban Operator Profile','PROFILE-A',{'erp_bridge_roles':json.dumps([dict(erp_role=ROLE,company='A',effective_until='2026-12-30')])})]
        for dt,name,values in cases:
            old=self.fx.doc(dt,name).as_dict()
            self.fx.update(dt,name,**values)
            with self.subTest(dt=dt),self.assertRaises((PermissionError,ValueError)):self.read(operator_session_token='OP-A')
            self.fx.update(dt,name,**{key:json.dumps(old[key]) if isinstance(old[key],list) else old[key] for key in values})
    def test_operation_scoped_mirror_requires_exact_resource_context(self):
        self.fx.terminal();self.fx.update('CFG Kanban Operator Profile','PROFILE-A',erp_bridge_roles=json.dumps([dict(erp_role=ROLE,company='A',operation='Pack')]))
        with self.assertRaises(PermissionError):self.read(operator_session_token='OP-A')
        self.fx.update('CFG Kanban Handling Unit','HU-A',current_operation='Pack')
        self.assertEqual(self.read(operator_session_token='OP-A')['focus']['visible_code'],'TAG-A')
    def test_missing_or_malformed_root_and_ambiguous_resolver_are_generic(self):
        for value in (None,[],{'name':'HU-A'},'x'*201):
            with self.subTest(value=type(value).__name__),self.assertRaises(ValueError):self.api.get_handling_unit_genealogy(scan_value=value)
        resolver=__import__('cfg_kanban.services.logistics_foundation',fromlist=['resolve_logistics_scan'])
        with patch.object(resolver,'resolve_logistics_scan',side_effect=ValueError('SECRET-B candidates')):
            with self.assertRaises(PermissionError) as error:self.api.get_handling_unit_genealogy(scan_value='ambiguous')
            self.assertNotIn('SECRET',str(error.exception))
    def test_pending_logistics_identity_keeps_authorized_view_but_not_foreign_declaration(self):
        self.fx.certificates();self.fx.terminal()
        module=types.ModuleType('cfg_kanban.services.output_declarations');module.pending_identity=lambda scan:{'name':'DECL-A'}
        import sys
        with patch.dict(sys.modules,{module.__name__:module}):
            reader=lambda:self.fx.access.Reader(profile=self.fx.doc('CFG Kanban Operator Profile','PROFILE-A'),session=self.fx.doc('CFG Kanban Operator Session','SESSION-A'),genealogy=False)
            self.assertEqual(self.fx.access.logistics_pending_output('TAG-A',reader())['qty'],75)
            self.fx.update('CFG Kanban Output Declaration','DECL-A',company='B',warehouse='WH-B')
            self.assertIsNone(self.fx.access.logistics_pending_output('TAG-A',reader()))

    def test_certificate_warehouse_ceiling_and_required_company_master_read(self):
        self.fx.certificates();self.fx.terminal()
        self.fx.put('Warehouse','OTHER-WH',company='A')
        self.fx.update('CFG Process Certificate Run','RUN-2',source_warehouse='OTHER-WH')
        self.fx.user_permissions['terminal']['Warehouse']=[Row(doc='WH-A',applicable_for=None)]
        data=self.read(operator_session_token='OP-A')
        self.assertNotIn('RUN-2',json.dumps(data['certificate_runs']))
        self.fx.denied.add(('Company','executor'))
        with self.assertRaises(PermissionError):self.read(operator_session_token='OP-A')
