"""Read-only scan facts with actual metadata; no native site posting is claimed."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch


class StockActivityTests(unittest.TestCase):
    def setUp(self):
        from cfg_kanban.tests.test_stock_certificate_view import StockCertificateViewTests,Row,ROOT,HU,RUN,OUTPUT
        self.Row,self.ROOT,self.HU,self.RUN,self.OUTPUT=Row,ROOT,HU,RUN,OUTPUT
        self.h=StockCertificateViewTests();self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.h.roles=['Stock User','Manufacturing User']
        self.f=self.h.frappe;self.f.whitelist=lambda *a,**kw:lambda fn:fn
        sys.modules['frappe.utils'].flt=lambda value:float(value or 0)
        base_meta=self.f.get_meta
        self.f.get_meta=lambda dt:Row(permissions=[Row(role='Stock User',permlevel=0,read=1)],
            get_field=lambda key:Row(fieldname=key,permlevel=self.h.levels.get((dt,key),0))) if dt=='Stock Entry' else base_meta(dt)
        def matches(row,filters):
            for key,value in (filters or {}).items():
                actual=row.get(key)
                if isinstance(value,(list,tuple)):
                    op,wanted=value
                    if op=='in' and actual not in wanted:return False
                    if op=='!=' and actual==wanted:return False
                    if op=='is' and wanted=='set' and actual in (None,''):return False
                elif actual!=value:return False
            return True
        def get_all(dt,filters=None,or_filters=None,fields=None,order_by=None,limit_page_length=0,**kw):
            self.h.queries.append((dt,copy.deepcopy(filters),fields))
            rows=[Row(copy.deepcopy(row)) for row in self.h.rows.get(dt,{}).values() if matches(row,filters)
                and (not or_filters or any(matches(row,{k:v}) for k,v in or_filters.items()))]
            if order_by:
                for item in reversed(order_by.split(',')):
                    key,*direction=item.strip().split()
                    rows.sort(key=lambda row:str(row.get(key) or ''),reverse=direction==['desc'])
            if limit_page_length:rows=rows[:limit_page_length]
            return [Row({field:row.get(field) for field in fields}) for row in rows] if fields else rows
        self.f.get_all=get_all
        declaration=types.ModuleType('cfg_kanban.services.output_declarations');declaration.identity_key=lambda code:'ID:'+str(code)
        modules=patch.dict(sys.modules,{'cfg_kanban.services.stock_certificate_view':self.h.service,
            declaration.__name__:declaration})
        modules.start();self.addCleanup(modules.stop)
        name='stock_activity_test_instance'
        spec=importlib.util.spec_from_file_location(name,ROOT/'services/stock_activity.py')
        self.service=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.service)
        unit=self.h.rows[HU]['H1'];unit.update(current_warehouse='F02',current_qty=200,reserved_qty=100,
            available_qty=100,identity_state='Active',quality_state='Released')
        self.h.rows[RUN]['R1'].update(repack_stock_entry='REP')
        self.h.rows['Stock Entry']['REP'].company='CO'
        self.h.rows[OUTPUT]['G1'].good_qty=5
        self.add_draw('D40',work_order='OLD-WO',used_qty=0,remaining_qty=100,material_trace=None)
        self.add_draw('D41',work_order='WO',used_qty=50,remaining_qty=0,material_trace='TRACE')
        self.add_draw('D42',work_order='WO',used_qty=50,remaining_qty=0,material_trace='TRACE')

    def add_draw(self,name,**values):
        return self.h.add(self.service.DRAW,name,source_handling_unit='H1',status='Used',material_run='RUN-'+name,**values)

    def view(self,unit='H1',contents=None,identity=None,**kw):
        before=copy.deepcopy(self.h.rows)
        value=self.h.rows[self.HU].get(unit) if unit else None
        result=self.service.activity(identity or self.Row(visible_code=value.handling_unit_id if value else '103-24'),
            value,contents,self.h.profile,self.h.session,**kw)
        self.assertEqual(before,self.h.rows)
        return result

    def test_live_case_distinguishes_reserved_stock_from_the_old_unused_floor_hold(self):
        item=self.view()['items'][0]
        self.assertEqual((item['posted_qty'],item['reserved_qty'],item['material_held'],item['free_qty']),(200,100,100,0))
        records={row['name']:row for row in item['records']}
        self.assertEqual(records['D40']['remaining_qty'],100)
        self.assertEqual(records['D41']['material_trace'],'TRACE')

    def test_output_and_native_repack_are_exact_draft_or_submitted_records_without_rates(self):
        self.h.rows[self.RUN]['R1'].status='Awaiting ERP Submission';self.h.rows['Stock Entry']['REP'].docstatus=0
        item=self.view()['items'][0]
        output=next(row for row in item['records'] if row['kind']=='Certification output')
        self.assertEqual(output['run']['name'],'R1');self.assertEqual(output['run']['erp']['docstatus'],0)
        self.assertEqual(output['run']['erp']['name'],'REP')
        self.h.rows['Stock Entry']['REP'].docstatus=1
        self.assertEqual(next(row for row in self.view()['items'][0]['records'] if row['kind']=='Certification output')['run']['erp']['docstatus'],1)

    def test_reserved_draws_resolve_their_actual_trace_and_native_consumption_draft(self):
        self.h.add('CFG Kanban Material Trace','TRACE',stock_entry='MAT-STE-12361',status='Draft')
        self.h.add('Stock Entry','MAT-STE-12361',company='CO',purpose='Material Consumption for Manufacture',docstatus=0,work_order='WO')
        record=next(row for row in self.view()['items'][0]['records'] if row['name']=='D41')
        self.assertEqual(record['trace']['stock_entry'],'MAT-STE-12361')
        self.assertEqual(record['trace']['erp']['docstatus'],0)

    def test_pending_additions_are_separate_from_posted_tag_stock_and_block_its_free_balance(self):
        row=self.h.group('G2','H1','103-24','2027-06-30','00101',status='Pending');row.good_qty=10
        item=self.view()['items'][0]
        self.assertEqual(item['posted_qty'],200);self.assertEqual(item['pending_output_qty'],10)
        self.assertTrue(item['blocked']);self.assertEqual(item['free_qty'],0)

    def test_pending_production_topup_also_keeps_posted_tag_stock_blocked(self):
        self.h.rows[self.service.DRAW]={}
        self.h.add(self.service.PRODUCTION_CLAIM,'TOPUP',stock_tag='H1',status='Pending',active_tag_key='KEY')
        item=self.view()['items'][0]
        self.assertEqual(item['posted_qty'],200);self.assertTrue(item['blocked']);self.assertEqual(item['free_qty'],0)

    def test_pending_declaration_shows_total_claim_and_remaining_without_fake_erp_stock(self):
        self.h.add(self.service.DECLARATION,'OUT',company='CO',item_code='ITEM',stock_uom='Nos',qty=75,
            status='Bound to Draft',warehouse='F02',work_order='WO',stock_entry='MFG',active_tag_key='ID:103-24')
        self.h.add('Stock Entry','MFG',company='CO',docstatus=0,purpose='Manufacture',work_order='WO')
        self.h.add(self.service.INPUT,'CLAIM',company='CO',source_declaration='OUT',certificate_process_run='R1',
            source_code='103-24',qty=10,released_qty=0,status='Pending ERP')
        item=self.view(unit=None,expected=dict(company='CO',item_code='ITEM'))['items'][0]
        self.assertIsNone(item['posted_qty']);self.assertEqual(item['pending_declared_qty'],75)
        self.assertEqual((item['pending_claimed_qty'],item['free_qty']),(10,65))
        self.assertEqual(item['records'][0]['erp']['docstatus'],0)

    def test_destination_history_includes_its_original_claim_and_current_source_balance(self):
        self.h.add(self.HU,'SOURCE',handling_unit_id='SOURCE-TAG',inventory_company='CO',item_code='ITEM',
            current_qty=75,reserved_qty=10,available_qty=65,stock_uom='Nos')
        self.h.add(self.service.INPUT,'CLAIM',company='CO',source_handling_unit='SOURCE',certificate_process_run='R1',
            source_code='ORIGINAL-MESH',qty=10,released_qty=0,status='Reserved',bound_stock_entry='MFG')
        row=next(row for row in self.view()['items'][0]['records'] if row['kind']=='Certification output')
        source=row['run']['sources'][0]
        self.assertEqual(source['source_code'],'ORIGINAL-MESH')
        self.assertEqual((source['balance']['current_qty'],source['balance']['free_qty']),(75,65))

    def test_only_current_loaded_bin_fills_are_inspected(self):
        self.h.add(self.HU,'BIN',handling_unit_id='BIN',tag_kind='Reusable Container',inventory_company='CO',current_warehouse='F02')
        contents=dict(current_contents=[self.Row(state='Loaded',content_handling_unit='H1')],
            history=[self.Row(state='Unloaded',content_handling_unit='OLD')])
        self.assertEqual(self.view('BIN',contents)['items'][0]['posted_qty'],200)
        self.assertEqual(self.view('BIN',dict(current_contents=[],history=contents['history']))['items'],[])

    def test_company_scope_and_field_permissions_hide_balances_without_generic_permission_errors(self):
        self.h.employee_company='OTHER'
        self.assertEqual(self.view()['items'],[])
        self.h.employee_company='CO';self.h.levels[(self.HU,'current_qty')]=1
        self.h.meta_cache={}
        item=self.view()['items'][0];self.assertIsNone(item['posted_qty'])
        self.h.roles=['Kanban Terminal'];self.h.meta_cache={}
        self.assertEqual(self.view()['items'],[])

    def test_mirrored_reader_can_inspect_without_native_stock_roles(self):
        self.h.roles=['Kanban Terminal'];self.h.profile.erp_bridge_roles=[self.Row(company='CO',erp_role='Stock User')]
        self.assertEqual(self.view()['items'][0]['posted_qty'],200)

    def test_stock_availability_total_does_not_grant_read_to_individual_material_draws(self):
        self.h.roles=['Stock User']
        item=self.view()['items'][0]
        self.assertEqual((item['material_held'],item['free_qty']),(100,0))
        self.assertTrue(item['restricted'])
        self.assertFalse(any(row['kind']=='Material Run claim' for row in item['records']))
        self.assertNotIn('OLD-WO',json.dumps(item))

    def test_operation_scoped_mirror_applies_only_to_the_verified_certificate_scope(self):
        self.h.roles=['Kanban Terminal']
        self.h.profile.erp_bridge_roles=[self.Row(company='CO',erp_role='Stock User',operation='Bundle')]
        self.assertEqual(self.view()['items'],[])
        result=self.view(expected=dict(company='CO',item_code='ITEM',operation='Bundle'))
        self.assertEqual(result['items'][0]['posted_qty'],200)
        self.assertEqual(self.view(expected=dict(company='CO',item_code='ITEM',operation='Other'))['items'],[])

    def test_private_fields_and_nonapproved_erp_columns_are_never_projected(self):
        self.h.rows[self.RUN]['R1'].update(settlement_authorization_json='SECRET',operator_session='TOKEN')
        self.h.rows['Stock Entry']['REP'].update(total_amount=999,signature='PRIVATE')
        value=json.dumps(self.view())
        for secret in ('SECRET','TOKEN','PRIVATE','total_amount','operator_session','source_snapshot_json'):
            self.assertNotIn(secret,value)

    def test_rpc_checks_run_scope_and_pins_original_claim_not_a_reused_bin(self):
        self.h.rows[self.RUN]['R1'].kanban_cycle='CYCLE'
        self.h.add(self.service.INPUT,'CLAIM',company='CO',certificate_process_run='R1',source_handling_unit='H1',
            source_code='REUSED-BIN',qty=10,released_qty=0,status='Reserved')
        process=types.SimpleNamespace(_require_run_operator=Mock(return_value=(self.h.profile,self.h.session)))
        inputs=types.SimpleNamespace(assert_scope=Mock())
        resolve=Mock(side_effect=AssertionError('Do not follow a reused physical identity'))
        with patch.dict(sys.modules,{'cfg_kanban.services.certificate_process':process,
                'cfg_kanban.services.certificate_inputs':inputs,
                'cfg_kanban.services.logistics_foundation':types.SimpleNamespace(resolve_logistics_scan=resolve),
                'cfg_kanban.services.container_contents':types.SimpleNamespace(container_status_for_unit=lambda unit:None)}):
            result=self.service.inspect_certificate_scan('CYCLE',input_name='CLAIM',operator_session_token='TOKEN')
            self.assertEqual(result['items'][0]['code'],'103-24');resolve.assert_not_called()
            self.h.rows[self.service.INPUT]['CLAIM'].certificate_process_run='OTHER'
            self.f.PermissionError=PermissionError
            self.f.throw=lambda message,*a:(_ for _ in ()).throw(PermissionError(message))
            with self.assertRaisesRegex(PermissionError,'outside this Certificate Process'):
                self.service.inspect_certificate_scan('CYCLE',input_name='CLAIM',operator_session_token='TOKEN')

    def test_wrong_item_pending_output_is_not_disclosed_to_another_certificate_run(self):
        self.h.rows[self.RUN]['R1'].item_code='OTHER'
        view=self.view(unit=None,expected=dict(company='CO',item_code='ITEM'))['items'][0]
        self.assertEqual(view['records'],[]);self.assertIsNone(view['pending_output_qty'])

    def test_read_queries_use_actual_custom_metadata_fieldnames(self):
        self.view()
        for doctype,filters,fields in self.h.queries:
            folder=doctype.lower().replace(' ','_');path=self.ROOT/'cfg_kanban/doctype'/folder/(folder+'.json')
            if path.exists():
                available={row['fieldname'] for row in json.loads(path.read_text())['fields']}|{'name','owner','creation','modified','docstatus'}
                self.assertTrue(set(fields or []).issubset(available),(doctype,set(fields or [])-available))
