"""Actual cookie endpoints + delegated Stock/Sales/sequence providers.

Offline native-read/Redis adapters: no site, database writes or ERP stock changes.
The pinned-native query/field suites and live guide cover Frappe integration.
"""
import copy
import hashlib
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from cfg_kanban.tests.test_network_display import Row, load
from cfg_kanban.tests.test_sales_delivery_queue import SalesEnv
from cfg_kanban.tests.test_stock_balance_floor import StockEnv, PROFILE


class TVScopeEnv(SalesEnv):
    def __init__(self):
        super().__init__()
        self.company_sets = {'OFFICE': {'A','B'}, 'OTHER': {'B'}}
        self.stock = StockEnv()
        for doctype, rows in self.stock.data.items():
            self.data.setdefault(doctype, {}).update(rows)
        self.stock.data=self.data;self.stock.hidden=self.hidden
        self.stock.denied_types=self.denied_types;self.stock.denied_fields=self.denied_fields
        self.frappe.get_meta=self.stock.meta
        self.frappe.db.get_single_value=lambda *args: '6'
        self.frappe.get_list=lambda d,**kw:self.read(d,user=self.frappe.session.user,
            fields=kw.get('fields') or ['name'],filters=kw.get('filters') or {},limit_page_length=kw.get('limit_page_length',1000))
        self.stock.service.update(frappe=self.frappe,readable_rows=self.read,get_permitted_fields=self.fields_for)
        self.stock.service['lists'].cached.__globals__['frappe']=self.frappe
        self.net.update(readable_rows=self.read)
        self.scope.update(readable_rows=self.read,get_permitted_fields=self.fields_for)
        self.prod.update(readable_rows=self.read,get_permitted_fields=self.fields_for)
        self.profile.company='B';self.profile.modified='sales-v1';self.profile.access_mode='Read Only'
        self.data['Sales Order']['SO'].company='B';self.data['Warehouse']['W'].company='B'
        self.add('Customer','CUSTOMER',customer_name='Customer')
        self.stock.profile.update(company='A',modified='stock-v1')
        self.root=self.add(PROFILE,'COMBINED',company='A',active=1,view_type='Profile Sequence',
            access_mode='Read Only',profile_name='Two-company TV',modified='root-v1',
            refresh_interval_seconds=30,sequence_entries=[Row(dashboard_profile='STOCK',page_seconds=5),Row(dashboard_profile='PROD',page_seconds=10)])
        self.sequence=load('services/dashboard_sequence.py',dict(frappe=self.frappe,hashlib=hashlib,json=json,
            lists=self.stock.service['lists'],get_permitted_fields=self.fields_for,readable_rows=self.read))
        mod=types.ModuleType('cfg_kanban.services.dashboard_sequence');mod.__dict__.update(self.sequence)
        self.sequence_patch=patch.dict(sys.modules,{mod.__name__:mod});self.sequence_patch.start()
        self.sync_children()

    def close(self):
        if hasattr(self,'sequence_patch'):self.sequence_patch.stop()
        if hasattr(self,'stock'):self.stock.close()
        super().close()

    def fields_for(self,doctype,**kwargs):
        fields=set(super().fields_for(doctype,**kwargs))
        if hasattr(self,'stock'):
            fields.update(self.stock.fields(doctype,**kwargs))
        return [f for f in fields if (doctype,f) not in self.denied_fields]

    def read(self,doctype,*,fields,filters,user,limit_page_length,parent_doctype=None,or_filters=None,**kwargs):
        self.read_calls.append((doctype,dict(user=user,parent=parent_doctype,fields=list(fields),filters=copy.deepcopy(filters))))
        if doctype in self.denied_types:raise PermissionError('No Read role')
        if doctype in ('Sales Order Item','CFG Kanban Stock Company') and not parent_doctype:
            raise AssertionError('Child reads require native parent context')
        rows=self.raw(doctype,filters)
        if or_filters:rows=[r for r in rows if any(self.fits(r,[f],doctype) for f in or_filters)]
        names=getattr(self,'company_sets',{}).get(user, {'A'} if user=='OFFICE' else {'B'})
        rows=[r for r in rows if (doctype,r.name) not in self.hidden
            and (doctype!='Company' or r.name in names) and (not r.get('company') or r.company in names)]
        return [Row({k:r.get(k) for k in fields}) for r in rows[:limit_page_length]]

    def sync_children(self):
        self.data['CFG Kanban Stock Company']={}
        for p in self.data[PROFILE].values():
            for i,row in enumerate(p.get('stock_companies') or []):
                name=p.name+'-'+str(i)
                row.update(name=name,parent=p.name,parentfield='stock_companies',parenttype=PROFILE)
                self.add('CFG Kanban Stock Company',name,**{k:v for k,v in row.items() if k!='name'})

    def approve_scope(self,profile='COMBINED',companies=None):
        pair=self.pairing();self.frappe.session.user='OFFICE'
        result=self.net['register_display'](pair['pairing_code'],'TV','A','Shared floor',profile,
            settings={} if companies is None else dict(approved_companies=companies))
        self.frappe.session.user='Guest';self.net['pairing_status']()
        self.local.request.cookies[self.net['DEVICE_COOKIE']]=self.cookies[self.net['DEVICE_COOKIE']][0]
        return self.data[self.net['DEVICE']][result['device']]


class NetworkDisplayScopeTests(unittest.TestCase):
    def setUp(self):self.e=TVScopeEnv();self.addCleanup(self.e.close)

    def test_explicit_two_company_stock_then_sales_keep_native_scope_and_guest_identity(self):
        device=self.e.approve_scope(companies=['A','B']);before=list(self.e.writes)
        first=self.e.net['display_data']()
        self.assertEqual(first['state'],'Active');self.assertEqual(first['mode'],'stock_balance')
        water=next(r for r in first['rows'] if r['item_code']=='FLV_WATER')
        self.assertEqual((water['company_0'],water['company_1'],water['combined_on_hand']),(1800,600,2400))
        second=self.e.net['display_data'](sequence_position=1,sequence_version=first['sequence']['version'])
        self.assertEqual(second['mode'],'sales_order_delivery');self.assertEqual(second['rows'][0]['sales_order'],'SO')
        self.assertEqual(second['sequence']['current_profile'],'PROD')
        self.assertFalse(second['profile']['can_control_dispatch']);self.assertEqual(second['profile']['access_mode'],'Read Only')
        self.assertEqual(device.company,'A');self.assertEqual(self.e.frappe.session.user,'Guest')
        self.assertEqual(before,self.e.writes)
        self.assertNotIn('_receipt_scope',first);self.assertNotIn('_display_scope',first)
        self.assertFalse(any(k in json.dumps(first)+json.dumps(second) for k in ('grand_total','salary','password','email_id')))

    def test_primary_only_does_not_implicitly_authorize_stock_company_or_sequence_source(self):
        for name in ('STOCK','COMBINED'):
            with self.subTest(name=name):
                with self.assertRaises(PermissionError):self.e.approve_scope(profile=name)
        self.assertFalse(self.e.data.get(self.e.net['DEVICE']))

    def test_saved_approved_list_and_child_config_cannot_exceed_native_company_access(self):
        self.e.company_sets['OFFICE']={'A'}
        with self.assertRaises(PermissionError):self.e.approve_scope(companies=['A','B'])
        self.e.company_sets['OFFICE']={'A','B'}
        with self.assertRaises(ValueError):self.e.approve_scope(companies=['B'])
        with self.assertRaises(ValueError):self.e.approve_scope(companies=['A','A'])
        with self.assertRaises(ValueError):self.e.approve_scope(companies=[])
        self.e.denied_fields.add(('CFG Kanban Stock Company','company'))
        with self.assertRaises(PermissionError):self.e.approve_scope(companies=['A','B'])

    def test_current_permission_revocations_refuse_warm_stock_cache_and_old_receipt(self):
        self.e.approve_scope(companies=['A','B']);first=self.e.net['display_data']()
        for hidden in [('Company','B'),('Warehouse','A2'),('Bin','FLV_WATER@A2')]:
            with self.subTest(hidden=hidden):
                self.e.hidden.add(hidden)
                self.assertEqual(self.e.net['display_data']()['state'],'Authorization Required')
                self.assertFalse(self.e.net['report_display'](first['render_receipt'],'Live')['acknowledged'])
                self.e.hidden.clear()
        self.e.denied_fields.add(('Bin','actual_qty'))
        self.assertEqual(self.e.net['display_data']()['state'],'Authorization Required')

    def test_filtered_item_membership_change_cannot_ack_old_data(self):
        self.e.approve_scope(companies=['A','B']);first=self.e.net['display_data']()
        self.e.hidden.add(('Item','FLV_WATER'))
        report=self.e.net['report_display'](first['render_receipt'],'Live')
        self.assertTrue(report['refresh_required']);self.assertFalse(report['acknowledged'])
        current=self.e.net['display_data'](render_receipt=first['render_receipt'])
        self.assertFalse(current['acknowledged']);self.assertNotIn('FLV_WATER',[r['item_code'] for r in current['rows']])

    def test_every_source_profile_and_stock_company_is_rechecked_before_each_delivery(self):
        self.e.approve_scope(companies=['A','B']);self.e.net['display_data']()
        self.e.hidden.add((PROFILE,'PROD'))
        self.assertEqual(self.e.net['display_data']()['state'],'Authorization Required')
        self.e.hidden.clear();self.e.profile.company='C'
        self.assertEqual(self.e.net['display_data']()['state'],'Authorization Required')
        self.e.profile.company='B';self.e.stock.profile.stock_companies[1].company='C';self.e.sync_children()
        self.assertEqual(self.e.net['display_data']()['state'],'Authorization Required')

    def test_source_configuration_change_restarts_cursor_and_invalidates_old_receipt(self):
        self.e.approve_scope(companies=['A','B']);first=self.e.net['display_data']()
        self.e.profile.modified='sales-v2'
        report=self.e.net['report_display'](first['render_receipt'],'Live')
        self.assertFalse(report['acknowledged'])
        changed=self.e.net['display_data'](sequence_position=1,sequence_version=first['sequence']['version'])
        self.assertEqual(changed['sequence']['index'],0)
        self.assertNotEqual(changed['sequence']['version'],first['sequence']['version'])

    def test_positions_never_select_another_profile_and_nested_or_unsupported_sources_fail_closed(self):
        self.e.approve_scope(companies=['A','B']);self.assertEqual(self.e.net['display_data'](sequence_position=19)['sequence']['index'],0)
        for pos in (-1,20,'STOCK'):
            with self.assertRaises(ValueError):self.e.net['display_data'](sequence_position=pos)
        self.e.profile.view_type='Management Summary'
        self.assertEqual(self.e.net['display_data']()['state'],'Authorization Required')
        self.e.profile.view_type='Profile Sequence'
        with self.assertRaisesRegex(ValueError,'nested'):self.e.net['display_data']()

    def test_only_current_source_quantities_are_built_and_multiple_tvs_reuse_source_cache(self):
        device=self.e.approve_scope(companies=['A','B']);self.e.read_calls.clear()
        # Approval already validated/cached both sources; polls must not rebuild.
        for _ in range(10):self.e.net['display_data']()
        self.assertFalse(any(d=='Bin' and 'actual_qty' in x['fields'] for d,x in self.e.read_calls))
        self.assertFalse(any(d=='Sales Order' for d,x in self.e.read_calls))
        self.assertEqual(device.company,'A')

    def test_device_and_scope_receipts_are_bound_and_reconfiguration_is_audited(self):
        device=self.e.approve_scope(companies=['A','B']);first=self.e.net['display_data']()
        self.assertTrue(self.e.net['report_display'](first['render_receipt'],'Live')['acknowledged'])
        # Tampering with a child outside controlled configuration fails closed.
        device.approved_companies=[dict(company='A')]
        self.assertEqual(self.e.net['display_data']()['state'],'Authorization Required')
        device.approved_companies=[dict(company='A'),dict(company='B')]
        self.e.frappe.session.user='OFFICE'
        self.e.net['configure_display'](device.name,'Configure','Reviewed scope',dict(approved_companies=['A','B'],display_scale=110))
        self.e.frappe.session.user='Guest'
        self.assertFalse(self.e.net['report_display'](first['render_receipt'],'Live')['acknowledged'])
        self.assertEqual(self.e.data[self.e.net['EVENT']][list(self.e.data[self.e.net['EVENT']])[-1]].reason,'Reviewed scope')

    def test_guest_cannot_use_manager_or_desk_drill_endpoints_or_scope_override(self):
        device=self.e.approve_scope(companies=['A','B'])
        for method,args in [('display_configuration',(device.name,)),('configure_display',(device.name,'Configure','forged'))]:
            with self.assertRaises(PermissionError):self.e.net[method](*args)
        with self.assertRaises(PermissionError):self.e.stock.service['snapshot'](self.e.stock.profile,'OFFICE')
        with self.assertRaises(PermissionError):self.e.stock.service['breakdown'](self.e.stock.profile,'OFFICE','TPJ','A','x')
        with self.assertRaises(TypeError):self.e.net['display_data'](company='C')
        with self.assertRaises(TypeError):self.e.net['display_data'](dashboard_profile='OTHER')

    def test_manager_picker_and_editor_include_only_complete_approved_company_scope(self):
        device=self.e.approve_scope(companies=['A','B']);self.e.frappe.session.user='OFFICE'
        config=self.e.net['display_configuration'](device.name)
        self.assertEqual(config['approved_companies'],['A','B']);self.assertNotIn('authorized_by',config)
        self.e.company_sets['OFFICE']={'A'}
        with self.assertRaises(PermissionError):self.e.net['display_history'](device.name)
        self.e.company_sets['OFFICE']={'A','B'}
        rows=self.e.net['profile_query'](PROFILE,'','name',0,20,dict(primary_company='A',approved_companies=['A','B']))
        self.assertIn('COMBINED',[r[0] for r in rows]);self.assertIn('STOCK',[r[0] for r in rows]);self.assertIn('PROD',[r[0] for r in rows])
        rows=self.e.net['profile_query'](PROFILE,'','name',0,20,dict(primary_company='A',approved_companies=['A']))
        self.assertNotIn('COMBINED',[r[0] for r in rows]);self.assertNotIn('STOCK',[r[0] for r in rows]);self.assertNotIn('PROD',[r[0] for r in rows])

    def test_stock_and_sequence_optional_header_company_use_their_actual_saved_scopes(self):
        self.e.root.company=None;self.e.stock.profile.company=None
        self.e.approve_scope(companies=['A','B'])
        self.assertEqual(self.e.net['display_data']()['mode'],'stock_balance')
        self.e.frappe.session.user='OFFICE'
        rows=self.e.net['profile_query'](PROFILE,'','name',0,20,dict(primary_company='A',approved_companies=['A','B']))
        self.assertIn('COMBINED',[r[0] for r in rows]);self.assertIn('STOCK',[r[0] for r in rows])
        self.e.stock.profile.company='C';self.e.frappe.session.user='Guest'
        self.assertEqual(self.e.net['display_data']()['state'],'Authorization Required')

    def test_second_company_production_uses_source_company_instead_of_device_primary(self):
        self.e.profile.update(view_type='Station Display',modified='production-v1')
        for doctype,old,new in [('CFG Kanban Master','MASTER','MASTER-B'),('CFG Kanban Cycle','CYCLE','CYCLE-B'),('Job Card','JC','JC-B'),('Work Order','WO','WO-B')]:
            values={k:copy.deepcopy(v) for k,v in self.e.data[doctype][old].items() if k not in ('doctype','name')}
            values['company']='B'
            if doctype=='CFG Kanban Cycle':values['work_order']='WO-B'
            self.e.add(doctype,new,**values)
        values={k:copy.deepcopy(v) for k,v in self.e.data['CFG Kanban Process Execution']['EXEC'].items() if k not in ('doctype','name')}
        values.update(kanban_cycle='CYCLE-B',kanban_master='MASTER-B',job_card='JC-B')
        self.e.add('CFG Kanban Process Execution','EXEC-B',**values)
        device=self.e.approve_scope(companies=['A','B'])
        result=self.e.net['display_data'](sequence_position=1)
        rows=[r for station in result['stations'] for r in station['rows']]
        self.assertEqual([r['name'] for r in rows],['EXEC-B'])
        self.assertEqual(device.company,'A');self.assertEqual(self.e.frappe.session.user,'Guest')

    def test_two_physical_devices_share_stock_builds_without_sharing_receipts(self):
        first=self.e.approve_scope(companies=['A','B']);cookie_a=self.e.local.request.cookies[self.e.net['DEVICE_COOKIE']]
        data_a=self.e.net['display_data']()
        self.e.local.request.cookies={}
        second=self.e.approve_scope(companies=['A','B']);cookie_b=self.e.local.request.cookies[self.e.net['DEVICE_COOKIE']]
        self.assertNotEqual(cookie_a,cookie_b);self.assertNotEqual(first.name,second.name)
        self.assertFalse(self.e.net['report_display'](data_a['render_receipt'],'Live')['acknowledged'])
        self.e.read_calls.clear()
        for cookie in (cookie_a,cookie_b)*3:
            self.e.local.request.cookies={self.e.net['DEVICE_COOKIE']:cookie}
            self.assertEqual(self.e.net['display_data']()['mode'],'stock_balance')
        self.assertFalse(any(d=='Bin' and 'actual_qty' in x['fields'] for d,x in self.e.read_calls))

    def test_scoped_render_ack_updates_health_and_scope_policy_change_marks_it_stale(self):
        self.e.root.company=None;device=self.e.approve_scope(companies=['A','B'])
        first=self.e.net['display_data']();self.e.net['report_display'](first['render_receipt'],'Live')
        meta=self.e.health['bulk']([device])[device.name]
        self.assertEqual(self.e.health['describe'](device,meta,self.e.root)['connection'],'Online')
        device.company_scope_hash='changed'
        self.assertEqual(self.e.health['describe'](device,meta,self.e.root)['connection'],'Stale')

    def test_new_company_child_is_controlled_and_migrates_with_standard_doctype_sync(self):
        root=Path(__file__).resolve().parents[1]
        folder=root/'cfg_kanban/doctype/cfg_kanban_display_company'
        meta=json.loads((folder/'cfg_kanban_display_company.json').read_text())
        self.assertEqual(meta['istable'],1);self.assertEqual(meta['fields'][0]['options'],'Company')
        self.assertIn('guard_write()', (folder/'cfg_kanban_display_company.py').read_text())


if __name__=='__main__':unittest.main()
