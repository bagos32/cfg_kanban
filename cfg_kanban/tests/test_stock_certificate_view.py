"""Read-only Logistics projection with real provenance and effective role matrices."""
import ast
import copy
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
import types
import unittest
from datetime import date
from unittest.mock import patch

from cfg_kanban.services import certificate_data_model as model

ROOT=Path(__file__).resolve().parents[1]
HU='CFG Kanban Handling Unit';CERT='CFG Process Certificate';RUN='CFG Process Certificate Run'
OUTPUT='CFG Certificate Output';PROGRESS='CFG Certificate Process Progress'

class Row(dict):
    __getattr__=dict.get
    __setattr__=dict.__setitem__


class StockCertificateViewTests(unittest.TestCase):
    def setUp(self):
        self.rows={};self.queries=[];self.roles=['Stock User'];self.allowed_companies=[];self.employee_company='CO'
        self.profile=Row(active=1,employee='EMP',erp_bridge_roles=[])
        self.session=Row(name='SESSION',terminal_user='terminal',active=1)
        self.levels={};self.meta_cache={}
        self.schema=dict(version=1,fields=model.definitions([
            dict(field_key='printed_expiry',label='Printed Expiry',data_type='Date',scan_identifier='D'),
            dict(field_key='output_serial',label='Bag Boundary',data_type='Data',scan_identifier='B',value_scope='Per Report')]))
        self.schema['schema_hash']=model.signature(self.schema)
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
        def get_all(dt,filters=None,fields=None,pluck=None,order_by=None,limit_page_length=0,**kw):
            self.queries.append((dt,copy.deepcopy(filters),fields))
            rows=[copy.deepcopy(r) for r in self.rows.get(dt,{}).values() if matches(r,filters)]
            if order_by:
                for segment in reversed(order_by.split(',')):
                    parts=segment.strip().split();key=parts[0]
                    rows.sort(key=lambda row:(row.get(key) is not None,row.get(key)),reverse=len(parts)>1 and parts[1]=='desc')
            if limit_page_length:rows=rows[:limit_page_length]
            return [r.get(pluck) for r in rows] if pluck else [Row({field:r.get(field) for field in fields}) for r in rows] if fields else rows
        def value(dt,name,fields='name',as_dict=False,**kw):
            rows=get_all(dt,name if isinstance(name,dict) else {'name':name})
            if not rows:return None
            row=rows[0]
            if isinstance(fields,list):return Row({k:row.get(k) for k in fields}) if as_dict else tuple(row.get(k) for k in fields)
            return row.get(fields)
        def meta(dt):
            if dt not in self.meta_cache:
                folder=dt.lower().replace(' ','_')
                doc=json.loads((ROOT/'cfg_kanban/doctype'/folder/(folder+'.json')).read_text())
                fields={f['fieldname']:Row(f,permlevel=self.levels.get((dt,f['fieldname']),f.get('permlevel',0))) for f in doc['fields']}
                self.meta_cache[dt]=Row(permissions=doc['permissions'],get_field=fields.get)
            return self.meta_cache[dt]
        self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row;self.addCleanup(self.db.close)
        def sql(query,args=None,as_dict=False):
            self.assertIn('row_number() over',query)
            self.assertTrue(query.startswith('select '));self.queries.append(('SQL',query,args))
            columns=set(self.service.PROGRESS_FIELDS)|{'status'}
            self.db.execute('drop table if exists `tabCFG Certificate Process Progress`')
            self.db.execute('create table `tabCFG Certificate Process Progress` ('+','.join('`'+k+'`' for k in sorted(columns))+')')
            for row in self.rows.get(PROGRESS,{}).values():
                self.db.execute('insert into `tabCFG Certificate Process Progress` values ('+','.join('?' for _ in columns)+')',tuple(row.get(k) for k in sorted(columns)))
            return [Row(dict(r)) for r in self.db.execute(query.replace('%s','?'),args)]
        fake=types.ModuleType('frappe');fake.get_all=get_all;fake.get_roles=lambda user:self.roles
        fake.get_meta=meta;fake.parse_json=lambda v:json.loads(v) if isinstance(v,str) else v
        fake.get_doc=lambda dt,name:Row(copy.deepcopy(self.rows[dt][name]))
        fake.db=Row(get_value=value,exists=lambda dt,filters:value(dt,filters),table_exists=lambda dt:dt in self.rows,sql=sql)
        fake.permissions=Row(get_user_permissions=lambda user:{'Company':self.allowed_companies},
            get_allowed_docs_for_doctype=lambda rows,dt:rows)
        utils=types.ModuleType('frappe.utils');utils.getdate=lambda:date(2026,12,26)
        adhoc=types.ModuleType('cfg_kanban.services.adhoc_tasks')
        adhoc.company_allowed=lambda profile,company:bool(profile.active and company==self.employee_company)
        patcher=patch.dict(sys.modules,{'frappe':fake,'frappe.utils':utils,adhoc.__name__:adhoc})
        patcher.start();self.addCleanup(patcher.stop);self.frappe=fake
        def load(name):
            spec=importlib.util.spec_from_file_location('cfg_stock_view_test_'+name,ROOT/'services'/(name+'.py'))
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
        evidence=load('certificate_output_evidence')
        patcher=patch.dict(sys.modules,{'cfg_kanban.services.certificate_output_evidence':evidence})
        patcher.start();self.addCleanup(patcher.stop)
        self.service=load('stock_certificate_view')
        self.add(HU,'H1',handling_unit_id='103-24',tag_kind='Main Stock Tag',inventory_company='CO',
            item_code='ITEM',stock_uom='Nos',batch_no=None,current_qty=10,process_certificate_set='SET')
        self.add(CERT,'CERT-1',handling_unit='H1',certificate_type='PRINT',certificate_set='SET',
            item_code='ITEM',stock_uom='Nos',kanban_cycle='CYCLE',status='Active',source_reference_doctype='Stock Entry',
            source_reference_name='REP',certificate_code_snapshot='PRINT',certificate_name_snapshot='Printed Bag',revision_snapshot=2,
            certified_qty=10,valid_from='2026-12-25',valid_until='2027-12-25',issued_on='2026-12-25')
        self.add('Stock Entry','REP',docstatus=1,purpose='Repack')
        self.add(RUN,'R1',company='CO',status='Completed',unified_inputs=1,kanban_cycle='CYCLE',
            item_code='ITEM',stock_uom='Nos',result_certificate_set='SET',output_handling_unit='H1',repack_stock_entry='REP',
            printed_expiry='2027-06-30',certificate_data_schema_json=json.dumps(self.schema))
        self.group('G1','H1','103-24','2027-06-30','00001')
        self.progress('P1','G1','2027-06-30','00001',quantity=10)
        self.add('Role','Stock User',disabled=0)
        self.add('CFG Kanban Permission Bridge','BRIDGE',company='CO',enabled=1)

    def add(self,dt,name,**values):
        row=Row(name=name,owner='terminal',**values);self.rows.setdefault(dt,{})[name]=row;return row

    def payload(self,expiry,boundary):
        return json.dumps(dict(schema_hash=self.schema['schema_hash'],values={'printed_expiry':expiry,'output_serial':boundary}))

    def group(self,name,unit,code,expiry,boundary,status='ERP Posted',run='R1'):
        return self.add(OUTPUT,name,company='CO',handling_unit=unit,tag_code=code,status=status,certificate_process_run=run,
            result_certificate_set='SET',printed_expiry=expiry,active_tag_key=name if status=='Pending' else None,
            certificate_data_json=self.payload(expiry,boundary))

    def progress(self,name,group,expiry,boundary,quantity=5,status='ERP Posted',sequence=1,run='R1'):
        return self.add(PROGRESS,name,output_group=group,certificate_process_run=run,status=status,sequence=sequence,
            good_qty=quantity,recorded_on='2026-12-25 12:00:00',printed_expiry=expiry,
            certificate_data_json=self.payload(expiry,boundary))

    def view(self,unit='H1',container=None,identity=None):
        unit=self.rows[HU].get(unit) if unit else None
        identity=identity or Row(visible_code=unit.handling_unit_id if unit else '103-24')
        before=copy.deepcopy(self.rows)
        result=self.service.details(identity,unit,container,self.profile,self.session)
        self.assertEqual(self.rows,before,'A read-only scan changed records')
        return result

    def test_scan_shows_issued_identity_validity_and_frozen_capture_fields(self):
        view=self.view()['items'][0]
        self.assertEqual(view['certificates'][0]['name'],'CERT-1')
        self.assertEqual(view['certificates'][0]['certificate_name_snapshot'],'Printed Bag')
        self.assertEqual(view['certificates'][0]['revision_snapshot'],2)
        report=view['reports'][0]
        self.assertEqual(report['stock_entry'],'REP');self.assertFalse(report['pending'])
        self.assertEqual({row['key']:row['value'] for row in report['fields']},
            {'printed_expiry':'2027-06-30','output_serial':'00001'})
        self.assertEqual(report['fields'][1]['label'],'Bag Boundary')

    def test_bin_uses_each_loaded_fill_and_never_the_unloaded_history(self):
        self.add(HU,'BIN',handling_unit_id='MESH_CONTAINER_3',tag_kind='Reusable Container',inventory_company='CO')
        result=self.view('BIN',{'current_contents':[Row(state='Loaded',content_handling_unit='H1'),
            Row(state='Unloaded',content_handling_unit='OLD')], 'history':[Row(content_handling_unit='OLD')]})
        self.assertEqual([row['handling_unit'] for row in result['items']],['H1'])
        self.assertFalse(any(dt==HU and 'OLD' in str(filters) for dt,filters,_ in self.queries))
        self.assertEqual(self.view('BIN',{'current_contents':[]})['items'],[])

    def test_second_output_group_never_borrows_first_group_expiry_or_boundary(self):
        self.add(HU,'H2',handling_unit_id='103-25',tag_kind='Main Stock Tag',inventory_company='CO',item_code='ITEM',stock_uom='Nos',current_qty=5,process_certificate_set='SET')
        self.rows[CERT]['CERT-2']=Row(self.rows[CERT]['CERT-1'],name='CERT-2',handling_unit='H2')
        self.group('G2','H2','103-25','2027-07-31','00021');self.progress('P2','G2','2027-07-31','00021')
        report=self.view('H2')['items'][0]['reports'][0]
        self.assertEqual(report['output_group'],'G2')
        self.assertEqual({row['key']:row['value'] for row in report['fields']},
            {'printed_expiry':'2027-07-31','output_serial':'00021'})
        self.assertEqual([r['name'] for r in report['lots']],['P2'])

    def test_mirrored_stock_role_reads_without_a_native_stock_role(self):
        self.roles=['Kanban Terminal']
        self.profile.erp_bridge_roles=[Row(erp_role='Stock User',company='CO')]
        self.assertTrue(self.view()['items'][0]['reports'])
        self.assertEqual(self.roles,['Kanban Terminal'])
        self.rows['CFG Kanban Permission Bridge']['BRIDGE'].enabled=0
        self.assertFalse(self.view()['items'][0]['reports'])
        self.assertTrue(self.view()['items'][0]['restricted'])

    def test_cross_company_requires_current_selected_mirror_and_terminal_company_scope(self):
        self.employee_company='OTHER';self.roles=['Kanban Terminal']
        self.assertEqual(self.view()['items'],[])
        self.profile.erp_bridge_roles=[Row(erp_role='Stock User',company='CO')]
        self.assertTrue(self.view()['items'][0]['reports'])
        self.allowed_companies=['OTHER']
        self.assertEqual(self.view()['items'],[])

    def test_revoked_or_expired_mirror_does_not_supply_certificate_data(self):
        self.roles=['Kanban Terminal'];self.profile.erp_bridge_roles=[Row(erp_role='Stock User',company='CO',effective_until='2026-12-01')]
        self.assertFalse(self.view()['items'][0]['reports'])
        self.profile.erp_bridge_roles[0].effective_until=None
        self.rows['Role']['Stock User'].disabled=1
        self.assertFalse(self.view()['items'][0]['reports'])

    def test_pending_output_is_visible_on_an_unactivated_tag_without_claiming_stock(self):
        self.rows[OUTPUT]={};self.rows[PROGRESS]={}
        self.rows[RUN]['R1'].status='Awaiting Source ERP Stock'
        self.group('PENDING',None,'103-24','2027-06-30','00101',status='Pending')
        self.progress('REPORT','PENDING','2027-06-30','00101',status='Recorded')
        view=self.view(None)['items'][0]
        self.assertIsNone(view['quantity']);self.assertTrue(view['tag_held'])
        self.assertTrue(view['reports'][0]['pending']);self.assertIsNone(view['reports'][0]['stock_entry'])
        self.assertEqual(view['reports'][0]['lots'][0]['name'],'REPORT')

    def test_private_auth_media_and_unapproved_fields_are_not_returned(self):
        self.rows[RUN]['R1'].update(settlement_authorization_json='SECRET',encrypted_token='SECRET')
        self.rows[CERT]['CERT-1'].evidence_references='https://private.invalid/token=SECRET'
        value=json.dumps(self.view(),default=str)
        for text in ['SECRET','evidence_references','settlement_authorization','terminal_user','operator_session']:
            self.assertNotIn(text,value)

    def test_field_permission_hides_group_capture_json_even_when_run_capture_is_readable(self):
        self.levels[(OUTPUT,'certificate_data_json')]=1
        view=self.view()['items'][0]
        self.assertNotIn('output_serial',[row['key'] for row in view['reports'][0]['fields']])
        self.assertIn('Read permission',view['reports'][0]['warning'])

    def test_invalid_schema_is_reported_without_loading_todays_master(self):
        self.rows[RUN]['R1'].certificate_data_schema_json='{}'
        report=self.view()['items'][0]['reports'][0]
        self.assertIn('Supervisor review',report['warning'])
        self.assertFalse(any(dt=='CFG Kanban Master' for dt,_,_ in self.queries))

    def test_revocation_is_visible_and_does_not_erase_printed_values(self):
        self.rows[CERT]['CERT-1'].status='Revoked'
        view=self.view()['items'][0]
        self.assertEqual(view['certificates'][0]['status'],'Revoked')
        self.assertEqual(view['reports'][0]['fields'][0]['value'],'2027-06-30')

    def test_window_limit_keeps_each_pending_groups_recent_reports(self):
        self.rows[OUTPUT]={};self.rows[PROGRESS]={};self.rows[RUN]['R1'].status='In Progress'
        for group,code,count in [('BUSY','103-24',50),('SMALL','103-25',2)]:
            self.group(group,None,code,'2027-06-30','00001',status='Pending')
            for i in range(count):self.progress(group+str(i),group,'2027-06-30',str(i),status='Recorded',sequence=i+1)
        self.add(HU,'H2',handling_unit_id='103-25',tag_kind='Main Stock Tag',inventory_company='CO',item_code='ITEM',stock_uom='Nos',current_qty=1)
        self.add(HU,'BIN',handling_unit_id='BIN',tag_kind='Reusable Container',inventory_company='CO')
        view=self.view('BIN',{'current_contents':[Row(state='Loaded',content_handling_unit='H1'),Row(state='Loaded',content_handling_unit='H2')]})
        by_tag={row['tag']:row for row in view['items']}
        self.assertEqual(len(by_tag['103-24']['reports'][-1]['lots']),20)
        self.assertTrue(by_tag['103-24']['reports'][-1]['reports_truncated'])
        self.assertEqual(len(by_tag['103-25']['reports'][-1]['lots']),2)

    def test_single_completion_generic_fields_are_visible_without_printed_date_or_boundary(self):
        schema=dict(version=1,fields=model.definitions([dict(field_key='reading',label='Measured Reading',data_type='Integer',scan_identifier='R')]))
        schema['schema_hash']=model.signature(schema)
        run=self.rows[RUN]['R1'];run.unified_inputs=0;run.printed_expiry=None
        run.certificate_data_schema_json=json.dumps(schema)
        run.certificate_data_json=json.dumps(dict(schema_hash=schema['schema_hash'],values={'reading':0}))
        self.rows[PROGRESS]={}
        view=self.view()['items'][0]
        self.assertEqual(view['reports'][0]['fields'][0]['value'],0)
        from cfg_kanban.services.certificate_output_evidence import certificate_output_evidence
        self.assertEqual(certificate_output_evidence('H1','SET','ITEM','Nos'),[])

    def test_transferred_stock_reads_exact_source_capture_without_browsing_source_company(self):
        self.employee_company='OTHER';self.allowed_companies=['OTHER']
        self.add(HU,'CHILD',handling_unit_id='CHILD',tag_kind='Main Stock Tag',inventory_company='OTHER',item_code='ITEM',stock_uom='Nos',current_qty=2,process_certificate_set='SET')
        self.rows[CERT]['CHILD-CERT']=Row(self.rows[CERT]['CERT-1'],name='CHILD-CERT',handling_unit='CHILD',
            source_reference_doctype=CERT,source_reference_name='CERT-1')
        view=self.view('CHILD')['items'][0]
        self.assertEqual(view['reports'][0]['source_tag'],'H1')
        self.assertEqual(view['reports'][0]['lots'][0]['quantity'],10)
        self.assertEqual(view['quantity'],2)
        self.assertEqual(view['reports'][0]['fields'][1]['value'],'00001')

    def test_generic_single_completion_uses_the_exact_output_group_capture(self):
        schema=dict(version=1,fields=model.definitions([
            dict(field_key='reading',label='Inspection Reading',data_type='Integer',scan_identifier='R')]))
        schema['schema_hash']=model.signature(schema)
        run=self.rows[RUN]['R1'];run.printed_expiry=None;run.certificate_data_json=None
        run.certificate_data_schema_json=json.dumps(schema)
        group=self.rows[OUTPUT]['G1'];group.printed_expiry=None
        group.certificate_data_json=json.dumps(dict(schema_hash=schema['schema_hash'],values={'reading':0}))
        self.rows[PROGRESS]={}
        view=self.view()['items'][0]
        self.assertEqual(view['reports'][0]['fields'][0]['value'],0)
        from cfg_kanban.services.certificate_output_evidence import certificate_output_evidence
        self.assertEqual(certificate_output_evidence('H1','SET','ITEM','Nos'),[])

    def test_inconsistent_loaded_stock_location_does_not_supply_bin_certificates(self):
        self.rows[HU]['H1'].current_warehouse='OTHER-WH'
        self.add(HU,'BIN',handling_unit_id='BIN',tag_kind='Reusable Container',inventory_company='CO',current_warehouse='BIN-WH')
        result=self.view('BIN',{'current_contents':[Row(state='Loaded',content_handling_unit='H1')]})
        self.assertEqual(result['items'],[])
        self.assertIn('inconsistent Company or location',result['notices'][0])

    def test_large_bins_are_explicitly_bounded_not_silently_missing(self):
        self.add(HU,'BIN',handling_unit_id='BIN',tag_kind='Reusable Container',inventory_company='CO')
        current=[]
        for i in range(25):
            name='CONT-'+str(i)
            self.add(HU,name,handling_unit_id=name,tag_kind='Main Stock Tag',inventory_company='CO',item_code='ITEM',stock_uom='Nos',current_qty=1)
            current.append(Row(state='Loaded',content_handling_unit=name))
        result=self.view('BIN',{'current_contents':current})
        self.assertTrue(result['truncated']);self.assertEqual(len(result['items']),20)
        self.assertEqual([row['tag'] for row in result['items']],[row.content_handling_unit for row in current[:20]])

    def test_existing_logistics_lookup_adds_the_projection_for_stock_bin_and_pending_qr(self):
        fn=next(n for n in ast.parse((ROOT/'api/logistics.py').read_text()).body
            if isinstance(n,ast.FunctionDef) and n.name=='lookup_logistics_tag')
        fn.decorator_list=[]
        membership={'current_contents':[Row(state='Loaded',content_handling_unit='H1')]}
        self.add(HU,'BIN',handling_unit_id='BIN',tag_kind='Reusable Container',inventory_company='CO')
        identity=Row(identity_type='Handling Unit',name='H1',visible_code='103-24')
        def stub(name,**values):
            module=types.ModuleType('cfg_kanban.services.'+name)
            module.__dict__.update(values);return module
        namespace=dict(frappe=self.frappe,require_operator=lambda token:(self.profile,self.session),
            _resolve_kanban_card_scan=lambda value:None,resolve_logistics_scan=lambda value:identity,
            can_stock_retag=lambda profile:False,_authorized_route_names=lambda profile:[],
            _responsibilities=lambda profile:set(),_can_view_all=lambda profile:False)
        sql=self.frappe.db.sql
        self.frappe.db.sql=lambda query,*a,**kw:sql(query,*a,**kw) if 'row_number() over' in query else []
        # Root authorization is exercised with the real provider in
        # test_logistics_stock_read_access. Isolate this certificate projection
        # adapter from importing an unrelated native Frappe model stack.
        root_reader=Row(terminal=False,native_roles=set(),user='terminal',companies=set())
        modules={'cfg_kanban.services.stock_certificate_view':self.service,
            'cfg_kanban.services.genealogy_access':stub('genealogy_access',
                assert_logistics_stock_read=lambda unit,profile,session:root_reader,
                Reader=lambda **kwargs:root_reader,QUALIFYING=set(),MANAGERS=set(),
                logistics_pending_output=lambda *args:None),
            'cfg_kanban.services.container_contents':stub('container_contents',container_status_for_unit=lambda unit:membership),
            'cfg_kanban.services.serial_evidence':stub('serial_evidence',active_serials_for_unit=lambda name:[]),
            'cfg_kanban.services.output_declarations':stub('output_declarations',pending_identity=lambda code:None),
            'cfg_kanban.services.stock_activity':stub('stock_activity',activity=lambda *a,**kw:dict(items=[],notices=[],truncated=False)),
            'cfg_kanban.services.hopper_inventory':stub('hopper_inventory',hopper_snapshot=lambda unit:None)}
        exec(compile(ast.Module(body=[fn],type_ignores=[]),'lookup','exec'),namespace)
        before=copy.deepcopy(self.rows)
        with patch.dict(sys.modules,modules):
            lookup=namespace['lookup_logistics_tag']
            result=lookup('103-24','TOKEN')
            self.assertEqual(result['certificate_details']['items'][0]['certificates'][0]['name'],'CERT-1')
            self.assertEqual(result['handling_unit']['name'],'H1')
            identity.update(name='BIN',visible_code='BIN')
            result=lookup('BIN','TOKEN')
            self.assertEqual(result['certificate_details']['items'][0]['tag'],'103-24')
            identity.update(identity_type='Registered Tag Identity',name='103-24',visible_code='103-24')
            self.group('PENDING','H1','103-24','2027-06-30','00011',status='Pending')
            result=lookup('103-24','TOKEN')
            self.assertTrue(result['certificate_details']['items'][0]['tag_held'])
            self.assertIsNone(result['handling_unit'])
        self.rows[OUTPUT].pop('PENDING')
        self.assertEqual(self.rows,before)
