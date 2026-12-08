"""Shared resource projection/cache/security contracts over the real pilot fixture."""
import copy
import json
import sys
import threading
import time
import types
import unittest
from unittest.mock import patch
from cfg_kanban.tests.test_production_resources import ResourceHarness,Doc,Row,ROOT

class Cache:
    def __init__(self):self.values={};self.mutex=threading.RLock()
    def get_value(self,key,**kw):
        row=self.values.get(key)
        return copy.deepcopy(row[0])if row and row[1]>time.time()else None
    def set_value(self,key,value,expires_in_sec=3600):self.values[key]=(copy.deepcopy(value),time.time()+expires_in_sec)
    def make_key(self,key):return key
    def lock(self,*a,**kw):return self.mutex

class BoardTests(ResourceHarness):
    def setUp(self):
        super().setUp();self.reader_calls=[];self.hidden=set();self.denied_fields=set();self.f.cache=Cache();self.f.has_permission=lambda *a,**kw:True
        util=self.modules['frappe.utils'];util.get_datetime=lambda x:x if hasattr(x,'year')else __import__('datetime').datetime.fromisoformat(str(x))
        self.doc('Company','CFG');self.f.local.site='fixture'
        for employee in ['F','P','Q','V']:self.doc('Employee',employee,employee_name=employee+' Name',salary='PRIVATE',personal_email='PRIVATE',cell_number='PRIVATE')
        fm=types.ModuleType('frappe.model');fm.get_permitted_fields=self.fields
        reader=types.ModuleType('cfg_kanban.services.display_read_access');reader.readable_rows=self.read
        self.patches=patch.dict(sys.modules,{fm.__name__:fm,reader.__name__:reader});self.patches.start();self.addCleanup(self.patches.stop)
        lists=self.load('dashboard_lists');self.lists_patch=patch.dict(sys.modules,{'cfg_kanban.services.dashboard_lists':lists});self.lists_patch.start();self.addCleanup(self.lists_patch.stop)
        self.board=self.load('process_sync_board')
        self.profile=Doc(name='PILOT',owner=self,company='CFG',profile_name='Four hoppers',view_type='Process Synchronization Board',access_mode='Read Only',show_statistics=1,refresh_interval_seconds=5,sync_columns=[],sync_resources=[],sync_rules=[],sync_tiles_per_page=4,sync_tile_columns=2,sync_text_scale=100,sync_layout='Resource Tiles',sync_sort='Resource Sequence')
    def fields(self,doctype,**kwargs):
        name='_'.join(doctype.lower().split());file=ROOT/'cfg_kanban/doctype'/name/(name+'.json')
        fields={r['fieldname']for r in json.loads(file.read_text())['fields']}if file.exists()else set().union(*(r.keys()for r in self.data.get(doctype,{}).values()))
        return (fields|{'name','modified','creation'})-{field for dt,field in self.denied_fields if dt==doctype}
    def read(self,doctype,*,user,fields,filters,limit_page_length,**kwargs):
        if user=='Guest':raise PermissionError('Guest has no production read scope')
        self.reader_calls.append((doctype,tuple(fields),filters,user))
        return [Row({k:r.get(k)for k in fields})for r in self.get_all(doctype,filters)if (doctype,r.name)not in self.hidden][:limit_page_length]
    def snapshot(self):return self.board.snapshot(self.profile,'office')
    def test_four_tiles_real_independent_states_and_reported_quantities(self):
        first,_=self.fill(1);second,_=self.fill(2);self.qc(second)
        result=self.snapshot();rows={r['name']:r for r in result['rows']}
        self.assertEqual(rows['R1']['status'],'Awaiting QC');self.assertEqual(rows['R2']['status'],'QC Released');self.assertEqual(rows['R3']['status'],'Available')
        self.assertEqual(rows['R2']['quantity'],8);self.assertEqual(rows['R2']['fill_percent'],80)
        self.assertEqual(result['profile']['columns'],2);self.assertEqual(result['profile']['page_rows'],4)
        self.assertEqual(result['statistics']['ready_to_fill'],2);self.assertEqual(result['statistics']['ready_for_consumption'],1)
    def test_shared_cache_reuses_build_and_rechecks_native_read_scope(self):
        calls=[];original=self.board._build
        def count(*a):calls.append(1);return original(*a)
        with patch.object(self.board,'_build',count):
            a=self.snapshot();b=self.snapshot();self.assertEqual(len(calls),1);self.assertEqual([(r['name'],r['status'],r['quantity'])for r in a['rows']],[(r['name'],r['status'],r['quantity'])for r in b['rows']])
            self.hidden.add((self.resources.RESOURCE,'R1'))
            with self.assertRaises(PermissionError):self.snapshot()
        self.assertEqual(len(calls),1)
    def test_warm_cache_qc_field_restriction_cannot_leak_readiness(self):
        self.fill();self.snapshot();self.denied_fields.add((self.resources.TASK,'qc_result'))
        with self.assertRaises(PermissionError):self.snapshot()
    def test_unreadable_required_fill_is_not_presented_as_empty(self):
        occ,_=self.fill();self.hidden.add((self.resources.FILL,occ.hopper_fill))
        with self.assertRaises(PermissionError):self.snapshot()
    def test_column_allowlist_and_configurations(self):
        for layout in ['Resource Tiles','Horizontal Rows','List','Process Stages']:
            self.profile.sync_layout=layout;self.assertEqual(self.board.configuration(self.profile)['layout'],layout)
        self.profile.sync_columns=[Row(column='salary',enabled=1,width_weight=10)]
        with self.assertRaises(ValueError):self.board.configuration(self.profile)
        self.profile.sync_columns=[];self.profile.access_mode='Supervisor'
        with self.assertRaises(ValueError):self.board.configuration(self.profile)
    def test_resource_fields_and_qc_evidence_are_summaries_only(self):
        occ,_=self.fill();self.qc(occ);result=self.snapshot();text=json.dumps(result,default=str)
        self.assertNotIn('PRIVATE',text);self.assertNotIn('SPEC-1',text);self.assertNotIn('policy_json',text);self.assertNotIn('execution_values',text)
        self.assertFalse(result['profile']['can_control_dispatch']);self.assertEqual(result['profile']['access_mode'],'Read Only')
        self.assertTrue(all(not any(k in fields for k in ['salary','personal_email','cell_number'])for dt,fields,f,u in self.reader_calls))
    def test_explicit_selection_requires_exact_company_and_reader_scope(self):
        self.profile.sync_resources=[Row(production_resource='R1',enabled=1,display_order=1),Row(production_resource='R2',enabled=1,display_order=2)]
        self.data[self.resources.RESOURCE]['R2'].company='OTHER'
        with self.assertRaises(PermissionError):self.snapshot()
    def test_display_rules_change_appearance_not_actual_state_or_order(self):
        occ,_=self.fill();self.profile.sync_rules=[Row(resource_status='Awaiting QC',display_colour='#123456',display_label='Test next',next_action='QC team scan resource',display_priority=3,warning_minutes=1,critical_minutes=2)]
        self.tick+=__import__('datetime').timedelta(minutes=3)
        row=next(r for r in self.snapshot()['rows']if r['name']=='R1')
        self.assertEqual(row['status'],'Awaiting QC');self.assertEqual(row['color'],'#123456');self.assertEqual(row['display_label'],'Test next');self.assertEqual(row['waiting_alert'],'Critical')
        self.assertFalse(self.data[self.resources.TASK][occ.qc_task].verified_on)
    def test_permission_checks_and_query_count_are_batched_not_per_resource(self):
        self.fill(1);self.fill(2);before=len(self.reader_calls);self.snapshot();count=len(self.reader_calls)-before
        self.assertLessEqual(count,24)
        # Dataset has four resources but each source group is read once per build,
        # followed by one lightweight native-scope revalidation per source group.
        build_calls=[(d,f)for d,f,filters,u in self.reader_calls if len(f)>1]
        self.assertEqual(len({d for d,f in build_calls}),len(build_calls))
    def test_event_revision_invalidation_rebuilds_shared_view(self):
        first=self.snapshot();self.fill();self.assertEqual(self.snapshot()['rows'][0]['status'],'Available')
        callbacks=self.callback[:];self.callback.clear()
        for callback in callbacks:callback()
        self.assertEqual(self.snapshot()['rows'][0]['status'],'Awaiting QC')
    def test_unauthorised_tv_cannot_call_provider_as_guest(self):
        with self.assertRaises(PermissionError):self.board.snapshot(self.profile,'Guest')
    def test_inactive_resource_and_held_cycle_are_never_green(self):
        occ,_=self.fill();self.qc(occ);self.data['CFG Kanban Cycle']['RINSE'].status='Hold';self.data[self.resources.RESOURCE]['R2'].active=0
        rows={r['name']:r for r in self.snapshot()['rows']}
        self.assertEqual(rows['R1']['status'],'QC Hold');self.assertEqual(rows['R2']['status'],'Unavailable')

if __name__=='__main__':unittest.main()
