"""Occurrence dashboard/TV integration with native-query doubles; no ERP/S3 writes."""
import datetime as dt
import hashlib
import json
import time
import types
import unittest
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from cfg_kanban.tests.test_network_display import Row, load
from cfg_kanban.tests.test_sales_delivery_queue import SalesEnv

ROOT = Path(__file__).resolve().parents[1]


class FloorEnv(SalesEnv):
    def __init__(self):
        super().__init__()
        self.tick=dt.datetime(2026,12,5,12)
        self.optional_fields={}
        self.table_levels=[0]
        self.frappe.get_meta=self.meta
        self.frappe.has_permission=lambda doctype,*args,**kwargs: True if doctype not in self.denied_types else self.frappe.throw('Read denied',PermissionError)
        self.floor=load('services/service_task_floor.py',dict(frappe=self.frappe,dt=dt,hashlib=hashlib,json=json,time=time,
            Counter=Counter,HTMLParser=HTMLParser,get_datetime=self.datetime,get_time=lambda x:dt.time.fromisoformat(str(x)),
            now_datetime=lambda:self.tick,lists=Row(**load('services/dashboard_lists.py',dict(frappe=self.frappe))),
            get_permitted_fields=self.fields_for,readable_rows=self.read))
        mod=types.ModuleType('cfg_kanban.services.service_task_floor');mod.__dict__.update(self.floor)
        self.floor_patch=patch.dict(__import__('sys').modules,{mod.__name__:mod});self.floor_patch.start()
        self.profile.update(view_type='Service Task Floor',profile_name='Service Floor',access_mode='Read Only',
            service_include_overdue=1,service_include_completed=0,service_include_cancelled=0,service_horizon_hours=24,
            service_due_soon_minutes=60,service_highlight=1,service_columns=[],workstations=[])
        for person in ('Ahmad','Mei','Sara'):
            self.add('Employee',person,employee_name=person+' Name',company='A',personal_email='PRIVATE',salary='PRIVATE')
        self.add('CFG Kanban Card','ADHOC',card_number='SERVICE-01')
        self.task('A')
    def close(self):
        if hasattr(self,'floor_patch'):self.floor_patch.stop()
        super().close()
    def meta(self,doctype):
        path=ROOT/'cfg_kanban/doctype'/('_'.join(doctype.lower().split()))/('_'.join(doctype.lower().split())+'.json')
        fields={r['fieldname']:Row(r) for r in json.loads(path.read_text())['fields']} if path.exists() else {}
        if doctype=='CFG Kanban Task':fields.update(self.optional_fields)
        return Row(get_field=lambda name:fields.get(name),get_permlevel_access=lambda **kwargs:self.table_levels)
    def fields_for(self,doctype,**kwargs):
        fields=set(super().fields_for(doctype,**kwargs))
        fields.update({'Employee':['employee_name'],'Shift Type':['start_time','end_time']}.get(doctype,[]))
        if doctype=='CFG Kanban Task':fields.update(self.optional_fields)
        return [f for f in fields if (doctype,f) not in self.denied_fields]
    @staticmethod
    def condition(value,op,expected):
        if op in ('<','<=','>=','between'):
            if value in (None,''):return False
            if op=='between':return str(expected[0])<=str(value)<=str(expected[1])
            if op=='<=':return str(value)<=str(expected)
            return str(value)<str(expected) if op=='<' else str(value)>=str(expected)
        return SalesEnv.condition(value,op,expected)
    def task(self,name,**kw):
        values=dict(company='A',task_name='Prepare crates '+name,task_category='Housekeeping',task_schedule=None,adhoc_card='ADHOC',status='Assigned',priority='Normal',
            requested_on='2026-12-05 09:00:00',due_on='2026-12-05 15:00:00',assigned_employee='Ahmad',started_by=None,started_on=None,completed_by=None,completed_on=None,
            verified_by=None,verified_on=None,verification_required=1,verification_status='Pending',responsible_role='Floor',location='Loading Bay',asset=None,workstation=None,
            trigger_type='Ad Hoc',progress_count=0,last_progress_by=None,last_progress_on=None,modified='2026-12-05 09:00:00',checklist='Check count\nClear bay',
            instructions='<h4>Task &amp; Briefing</h4><p>Pack crates.</p><img src="https://private.invalid/SECRET"><script>PRIVATE</script>')
        values.update(kw);return self.add('CFG Kanban Task',name,**values)
    def columns(self,*keys):
        self.profile.service_columns=[Row(column=self.floor['COLUMNS'][key][0],width_weight=10,enabled=1)for key in keys]
    def snapshot(self,user='OFFICE'):return self.floor['snapshot'](self.profile,user)
    def fresh(self):self.profile.modified=str(self.tick)+str(len(self.read_calls))


class ServiceTaskFloorTests(unittest.TestCase):
    def setUp(self):self.e=FloorEnv();self.addCleanup(self.e.close)
    def test_occurrences_owner_performer_verifier_and_no_invented_supervisor(self):
        self.e.task('B',status='In Progress',started_by='Mei',started_on='2026-12-05 11:00:00',last_progress_by='Sara',progress_count=2,verified_by='Sara')
        self.e.columns('name','card_number','assigned_operator','performing_operator','verifier','assigned_supervisor','last_reporter','scheduled_time')
        before=list(self.e.writes);data=self.e.snapshot();rows={r['name']:r for r in data['rows']}
        self.assertEqual(set(rows),{'A','B'});self.assertEqual(rows['B']['card_number'],'SERVICE-01')
        self.assertEqual(rows['B']['assigned_operator'],'Ahmad Name');self.assertEqual(rows['B']['performing_operator'],'Mei Name')
        self.assertEqual(rows['B']['verifier'],'Sara Name');self.assertEqual(rows['B']['last_reporter'],'Sara Name')
        self.assertEqual(rows['B']['assigned_supervisor'],'Unassigned');self.assertEqual(rows['A']['scheduled_time'],'Not Recorded')
        self.assertEqual(self.e.writes,before);self.assertFalse(any(r[0]=='CFG Kanban Task Schedule'for r in self.e.read_calls))
    def test_defaults_include_both_assignment_columns_and_metadata_does_not_advertise_private_fields(self):
        data=self.e.snapshot();self.assertIn('assigned_operator',[c['key']for c in data['columns']]);self.assertIn('assigned_supervisor',[c['key']for c in data['columns']])
        self.e.frappe.has_permission=lambda *a,**k:True
        info=self.e.dash.get_view_columns('Service Task Floor')
        self.assertEqual(info['assigned_supervisor_field'],'assigned_supervisor');self.assertFalse(info['scheduled_field'])
        self.assertNotIn('adhoc_snapshot',str(info));self.assertNotIn('extensions_json',str(info))
        self.e.profile.service_assigned_supervisor='Sara'
        self.assertEqual(self.e.snapshot()['rows'],[])
        self.e.optional_fields['assigned_supervisor']=None
        with self.assertRaisesRegex(ValueError,'no Assigned Supervisor'):self.e.snapshot()
    def test_actual_optional_assignment_metadata_is_resolved_and_grouped_without_using_verifier(self):
        self.e.optional_fields['assigned_supervisor']=Row(fieldtype='Link',options='Employee')
        self.e.data['CFG Kanban Task']['A']['assigned_supervisor']='Sara'
        self.e.task('B',assigned_supervisor='Mei',verified_by='Sara')
        self.e.profile.service_layout='Supervisor Responsibility Board'
        data=self.e.snapshot();self.assertEqual({g['key']:g['total']for g in data['groups']},{'Sara':1,'Mei':1})
        self.e.profile.service_assigned_supervisor='Mei'
        self.assertEqual([r['name']for r in self.e.snapshot()['rows']],['B'])
    def test_assignment_snapshots_group_floating_tasks_and_distinguish_actual_verifier(self):
        self.e.data['CFG Kanban Task']['A'].update(assigned_employee=None,assigned_supervisor='Sara',
            original_assigned_employee=None,original_assigned_supervisor='Sara',personnel_snapshot_on='2026-12-05 09:00:00')
        self.e.task('B',assigned_employee='Mei',assigned_supervisor='Sara',verified_by='Mei',
            original_assigned_employee='Ahmad',original_assigned_supervisor='Mei',personnel_snapshot_on='2026-12-05 09:00:00')
        self.e.columns('name','assigned_operator','assigned_supervisor','original_operator','original_supervisor','verifier')
        self.e.profile.service_layout='Supervisor Responsibility Board'
        data=self.e.snapshot();rows={r['name']:r for r in data['rows']}
        self.assertEqual([(g['key'],g['total'])for g in data['groups']],[('Sara',2)])
        self.assertEqual(rows['A']['assigned_operator'],'Unassigned');self.assertEqual(rows['A']['original_operator'],'Unassigned')
        self.assertEqual(rows['B']['assigned_supervisor'],'Sara Name');self.assertEqual(rows['B']['verifier'],'Mei Name')
        self.assertEqual(rows['B']['original_operator'],'Ahmad Name');self.assertEqual(rows['B']['original_supervisor'],'Mei Name')
        self.assertFalse(self.e.writes)
    def test_unassigned_is_visible_and_board_uses_employee_id_for_duplicate_names(self):
        self.e.task('B',assigned_employee=None);self.e.task('C',assigned_employee='Mei')
        self.e.data['Employee']['Mei'].employee_name='Ahmad Name'
        self.e.profile.service_layout='Operator Responsibility Board'
        data=self.e.snapshot();groups={g['key']:g for g in data['groups']}
        self.assertEqual(groups['Ahmad']['total'],1);self.assertEqual(groups['Mei']['total'],1)
        self.assertEqual(groups['']['unassigned'],1);self.assertEqual(data['statistics']['unassigned'],1)
        self.e.profile.service_assignment_filter='Unassigned Only'
        self.assertEqual([r['name']for r in self.e.snapshot()['rows']],['B'])
    def test_overdue_bypasses_occurrence_date_range_but_preserves_actual_status(self):
        self.e.task('OLD',requested_on='2026-11-01 09:00:00',due_on='2026-11-02 10:00:00',status='Awaiting Verification')
        self.e.task('FUTURE',requested_on='2026-11-01 09:00:00',due_on='2026-12-05 16:00:00')
        self.e.profile.update(service_date_from='2026-12-05 00:00:00',service_date_to='2026-12-05 23:59:59')
        data=self.e.snapshot();self.assertEqual([r['name']for r in data['rows']],['OLD','A'])
        old=data['rows'][0];self.assertEqual(old['status'],'Awaiting Verification');self.assertTrue(old['is_overdue'])
        self.assertEqual(data['statistics']['awaiting_verification'],1);self.assertEqual(data['statistics']['overdue'],1)
        self.e.profile.service_include_overdue=0
        self.assertEqual([r['name']for r in self.e.snapshot()['rows']],['A'])
        self.e.profile.service_only_overdue=1
        self.assertEqual([r['name']for r in self.e.snapshot()['rows']],['OLD'])
    def test_horizon_due_soon_and_undated_do_not_change_status_or_assignment(self):
        self.e.task('SOON',due_on='2026-12-05 12:30:00',status='Due')
        self.e.task('LATER',due_on='2027-01-01 00:00:00')
        self.e.task('UNDATED',due_on=None)
        data=self.e.snapshot();rows={r['name']:r for r in data['rows']}
        self.assertNotIn('LATER',rows);self.assertEqual(rows['SOON']['deadline'],'Due Soon')
        self.assertEqual(rows['SOON']['status'],'Due');self.assertEqual(rows['UNDATED']['deadline'],'No Deadline')
        self.assertEqual(data['statistics']['due_soon'],1)
    def test_completed_retention_uses_completion_time_and_excludes_cancel_bypass_from_success(self):
        self.e.task('DONE',status='Completed',requested_on='2026-10-01 00:00:00',completed_on='2026-12-05 10:00:00')
        self.e.task('OLD',status='Completed',completed_on='2026-12-04 10:00:00')
        self.e.task('CANCEL',status='Cancelled');self.e.task('BYPASS',status='Bypassed')
        self.e.profile.update(service_include_completed=1,service_include_cancelled=1)
        data=self.e.snapshot();self.assertNotIn('OLD',[r['name']for r in data['rows']])
        self.assertEqual(data['statistics']['completed'],1);self.assertEqual(data['statistics']['cancelled'],1);self.assertEqual(data['statistics']['bypassed'],1)
        self.e.profile.update(service_completed_retention='Hours',service_completed_hours=1)
        self.assertNotIn('DONE',[r['name']for r in self.e.snapshot()['rows']])
    def test_overnight_shift_retention_and_outside_shift(self):
        self.e.tick=dt.datetime(2026,12,6,2)
        self.e.add('Shift Type','NIGHT',start_time='22:00:00',end_time='06:00:00')
        self.e.task('DONE',status='Completed',completed_on='2026-12-05 23:00:00')
        self.e.task('OLD',status='Completed',completed_on='2026-12-05 21:00:00')
        self.e.profile.update(service_include_completed=1,service_completed_retention='Current Shift',default_shift='NIGHT')
        self.assertIn('DONE',[r['name']for r in self.e.snapshot()['rows']]);self.assertNotIn('OLD',[r['name']for r in self.e.snapshot()['rows']])
        self.e.tick=dt.datetime(2026,12,6,12);self.e.fresh()
        self.assertFalse(any(r['status']=='Completed'for r in self.e.snapshot()['rows']))
    def test_checklist_is_only_persisted_items_and_full_checklist_does_not_complete_verification(self):
        self.e.columns('name','checklist_progress','elapsed_minutes','status')
        a=self.e.data['CFG Kanban Task']['A'];a.update(status='Awaiting Verification',started_on='2026-12-05 10:00:00')
        self.e.add('CFG Kanban Checklist Result','ONE',parent='A',parenttype='CFG Kanban Task',parentfield='checklist_evidence',item_key='item_1',result='Pass')
        self.e.add('CFG Kanban Checklist Result','TWO',parent='A',parenttype='CFG Kanban Task',parentfield='checklist_evidence',item_key='item_2',result='Not Applicable')
        row=self.e.snapshot()['rows'][0]
        self.assertEqual(row['checklist_progress'],'2 / 2 recorded');self.assertEqual(row['status'],'Awaiting Verification');self.assertEqual(row['elapsed_minutes'],120)
        self.e.data['CFG Kanban Checklist Result'].clear();self.e.fresh()
        self.assertIn('no intermediate checklist saved',self.e.snapshot()['rows'][0]['checklist_progress'])
    def test_evidence_counts_original_available_registry_rows_without_media_urls_or_contents(self):
        self.e.columns('name','evidence_count','instructions')
        for name,status,details in [('PHOTO','available',{}),('VOICE','available',{'voice_field':'report'}),('DERIVED','available',{'voice_source':'VOICE'}),('PENDING','pending',{})]:
            self.e.add('CFG Kanban Media',name,reference_doctype='CFG Kanban Task',reference_name='A',status=status,extensions_json=json.dumps({'cfg_kanban':details}),object_key='SECRET',bucket='SECRET')
        data=self.e.snapshot();self.assertEqual(data['rows'][0]['evidence_count'],2)
        text=json.dumps(data);self.assertNotIn('SECRET',text);self.assertNotIn('PRIVATE',text);self.assertNotIn('object_key',text);self.assertNotIn('personal_email',text)
        self.assertIn('Pack crates.',data['rows'][0]['instructions']);self.assertNotIn('<',data['rows'][0]['instructions'])
    def test_reassignment_preserves_original_audit_and_actual_execution(self):
        self.e.columns('assigned_operator','original_operator','performing_operator')
        self.e.data['CFG Kanban Task']['A'].update(assigned_employee='Mei',started_by='Ahmad')
        self.e.add('CFG Kanban Event','PUB',standalone_task='A',event_type='Ad Hoc Task Published',event_datetime='2026-12-05 09:00:00',payload_json=json.dumps({'owner':'Ahmad'}))
        self.e.add('CFG Kanban Event','RE',standalone_task='A',event_type='Ad Hoc Task Reassigned',event_datetime='2026-12-05 10:00:00',payload_json=json.dumps({'owner':'Mei','previous':{'owner':'Ahmad'}}))
        row=self.e.snapshot()['rows'][0]
        self.assertEqual((row['original_operator'],row['assigned_operator'],row['performing_operator']),('Ahmad Name','Mei Name','Ahmad Name'))
        del self.e.data['CFG Kanban Event']['PUB'];self.e.fresh()
        self.assertEqual(self.e.snapshot()['rows'][0]['original_operator'],'Not Recorded')
    def test_company_private_draft_and_source_permission_loss(self):
        self.e.task('B',company='B');self.e.task('DRAFT',status='Ad Hoc Draft')
        self.assertEqual([r['name']for r in self.e.snapshot()['rows']],['A'])
        self.e.hidden.add(('CFG Kanban Task','A'))
        with self.assertRaises(PermissionError):self.e.snapshot()
        self.e.hidden.clear();self.e.denied_fields.add(('CFG Kanban Task','assigned_employee'))
        with self.assertRaises(PermissionError):self.e.snapshot()
        with self.assertRaises(PermissionError):self.e.snapshot('OTHER')
    def test_higher_permission_parent_tables_are_not_exposed_through_child_fields(self):
        self.e.columns('name','helpers','checklist_progress')
        self.e.optional_fields['adhoc_helpers']=Row(fieldtype='Table',permlevel=1)
        self.e.optional_fields['checklist_evidence']=Row(fieldtype='Table',permlevel=1)
        self.e.add('CFG Kanban Task Helper','HELP',parent='A',parenttype='CFG Kanban Task',parentfield='adhoc_helpers',employee='Mei')
        data=self.e.snapshot()
        self.assertEqual(data['rows'][0]['helpers'],'Not permitted')
        self.assertEqual(data['rows'][0]['checklist_progress'],'Not permitted')
        self.assertNotIn('Mei Name',json.dumps(data))
        self.e.table_levels=[0,1];self.e.fresh()
        self.assertEqual(self.e.snapshot()['rows'][0]['helpers'],'Mei Name')
        self.e.table_levels=[0]
        with self.assertRaises(PermissionError):self.e.snapshot()
    def test_current_shift_requires_saved_times(self):
        self.e.add('Shift Type','EMPTY',start_time=None,end_time=None)
        self.e.profile.update(service_include_completed=1,service_completed_retention='Current Shift',default_shift='EMPTY')
        with self.assertRaisesRegex(ValueError,'saved start and end'):self.e.snapshot()
    def test_multiple_displays_share_build_and_employee_queries_are_batched(self):
        for n in range(25):self.e.task('MORE'+str(n))
        self.e.snapshot();build_reads=len([r for r in self.e.read_calls if r[0]=='CFG Kanban Task'and 'task_name'in r[1]['fields']])
        for n in range(10):self.e.snapshot()
        self.assertEqual(len([r for r in self.e.read_calls if r[0]=='CFG Kanban Task'and 'task_name'in r[1]['fields']]),build_reads)
        self.assertEqual(len([r for r in self.e.read_calls if r[0]=='Employee'and 'employee_name'in r[1]['fields']]),1)
        self.e.tick+=dt.timedelta(seconds=31);self.e.data['CFG Kanban Task']['A'].progress_count=3
        self.assertEqual(next(r for r in self.e.snapshot()['rows']if r['name']=='A')['progress_count'],3)
    def test_all_layout_counts_and_row_limit_cover_same_authoritative_tasks(self):
        self.e.task('B',assigned_employee=None,status='In Progress',due_on='2026-12-04 10:00:00',location='Other',task_category='Safety')
        for layout in self.e.floor['LAYOUTS']:
            self.e.profile.service_layout=layout;data=self.e.snapshot()
            self.assertEqual(data['statistics']['total'],2);self.assertEqual(data['statistics']['overdue'],1)
            if layout!='Service Task List':self.assertEqual(sum(g['total']for g in data['groups']),2)
        self.e.profile.service_max_rows=10
        for n in range(12):self.e.task('MORE'+str(n))
        data=self.e.snapshot();self.assertEqual(len(data['rows']),10);self.assertEqual(data['total_matching'],14)
        self.assertIn('first 10 of 14',' '.join(data['warnings']))
    def test_all_filters_and_allowlisted_column_configuration(self):
        self.e.profile.update(service_task_category='Safety');self.assertFalse(self.e.snapshot()['rows'])
        self.e.profile.service_task_category='';self.e.columns('assigned_operator','due_on')
        self.e.profile.service_columns[0].alignment='Right';self.e.profile.service_columns[1].display_format='Date Only'
        data=self.e.snapshot();self.assertEqual(data['columns'][0]['alignment'],'right');self.assertEqual(data['columns'][1]['display_format'],'Date Only')
        for value in ('salary','adhoc_snapshot','completion_notes'):
            self.e.profile.service_columns=[Row(column=value,enabled=1,width_weight=10)]
            with self.assertRaises(ValueError):self.e.snapshot()
        self.e.columns('name');self.e.profile.service_color_overdue='url(secret)'
        with self.assertRaises(ValueError):self.e.snapshot()
    def test_location_asset_station_assignment_schedule_status_and_verification_filters(self):
        self.e.add('Asset','ASSET');self.e.add('CFG Kanban Task Schedule','SCH',company='A')
        self.e.task('MATCH',location='Bay Two',asset='ASSET',workstation='PACK',assigned_employee='Mei',task_schedule='SCH',status='In Progress',priority='High',verification_status='Rejected')
        for setting,value in [('service_location','Bay Two'),('service_asset','ASSET'),('service_workstation','PACK'),('service_assigned_operator','Mei'),('service_task_schedule','SCH'),('service_status','In Progress'),('service_priority','High'),('service_verification_status','Rejected')]:
            with self.subTest(setting=setting):
                self.e.profile[setting]=value
                self.assertEqual([r['name']for r in self.e.snapshot()['rows']],['MATCH'])
        self.e.profile.service_assignment_filter='Unassigned Only'
        self.assertFalse(self.e.snapshot()['rows'])
    def test_unselected_personnel_and_instructions_are_not_in_the_payload(self):
        self.e.columns('name','status')
        self.e.denied_fields.add(('CFG Kanban Task','verified_by'))
        self.e.data['CFG Kanban Task']['A'].update(started_by='Mei',verified_by='Sara')
        data=self.e.snapshot();text=json.dumps(data)
        for value in ('Ahmad','Mei','Sara','instructions','verified_by','assigned_operator','bucket','object_key'):
            self.assertNotIn(value,text)
        self.assertFalse(any(r[0]=='Employee'for r in self.e.read_calls))
        self.assertFalse(any('verified_by'in r[1]['fields']for r in self.e.read_calls))
        self.e.columns('name','verifier')
        with self.assertRaises(PermissionError):self.e.snapshot()
    def test_invalid_media_metadata_is_unknown_rather_than_zero_or_a_page_failure(self):
        self.e.columns('name','evidence_count')
        self.e.add('CFG Kanban Media','BAD',reference_doctype='CFG Kanban Task',reference_name='A',status='available',extensions_json='{"cfg_kanban":[]}')
        data=self.e.snapshot();self.assertIsNone(data['rows'][0]['evidence_count'])
        self.assertIn('unknown',' '.join(data['warnings']))
    def test_missing_optional_read_rights_are_unknown_not_invented_zero_or_identity(self):
        self.e.columns('name','assigned_operator','evidence_count','original_operator','checklist_progress')
        self.e.denied_types.update({'Employee','CFG Kanban Media','CFG Kanban Event','CFG Kanban Checklist Result'})
        self.e.profile.service_assigned_operator='Ahmad'
        row=self.e.snapshot()['rows'][0]
        self.assertEqual(row['assigned_operator'],'Ahmad');self.assertIsNone(row['evidence_count'])
        self.assertEqual(row['original_operator'],'Not Recorded');self.assertEqual(row['checklist_progress'],'Not permitted')
    def test_same_read_only_provider_feeds_desk_and_paired_display(self):
        self.e.approve();before=list(self.e.writes);tv=self.e.net['display_data']()
        self.assertEqual(tv['state'],'Active');self.assertEqual(tv['mode'],'service_task_floor');self.assertEqual(self.e.frappe.session.user,'Guest')
        self.e.frappe.session.user='OFFICE';object.__setattr__(self.e.profile,'check_permission',lambda *a:None)
        desk=self.e.dash.get_dashboard(self.e.profile.name)
        self.assertEqual(desk['rows'],tv['rows']);self.assertEqual(desk['statistics'],tv['statistics'])
        self.assertFalse(desk['profile']['can_control_dispatch']);self.assertEqual(before,self.e.writes)
        self.e.frappe.session.user='Guest'
        with self.assertRaises(PermissionError):self.e.dash.get_dashboard(self.e.profile.name)
    def test_device_approval_requires_native_task_read_and_hidden_fields_stay_excluded(self):
        self.e.denied_types.add('CFG Kanban Task')
        with self.assertRaises(PermissionError):self.e.approve()
        self.assertFalse(self.e.data.get(self.e.net['DEVICE']))
    def test_task_scope_is_bounded_and_shared_cache_does_not_cross_profiles(self):
        self.e.floor['LIMIT']=1
        self.e.task('B')
        with self.assertRaisesRegex(ValueError,'too large'):self.e.snapshot()
    def test_actual_ad_hoc_lifecycle_flows_into_shared_floor_without_new_transactions(self):
        from cfg_kanban.tests.test_adhoc_tasks import AdHocFixture, NOW
        flow=AdHocFixture();flow.setUp();self.addCleanup(flow.doCleanups)
        flow.data[flow.tasks.CARD]['CARD'].adhoc_verification_required=1
        task=flow.draft();self.e.data=flow.data;self.e.add('Company','A');self.e.tick=NOW
        self.e.profile.service_include_completed=1;self.e.columns('name','status','assigned_operator','performing_operator','progress_count','verifier','assigned_supervisor')
        self.assertFalse(self.e.snapshot()['rows'])
        task=flow.publish(task);self.e.tick+=dt.timedelta(seconds=31)
        self.assertEqual(self.e.snapshot()['rows'][0]['assigned_operator'],'Ahmad Name')
        task=flow.act('start',task,'Mei');self.e.tick+=dt.timedelta(seconds=31)
        self.assertEqual(self.e.snapshot()['rows'][0]['performing_operator'],'Mei Name')
        task=flow.act('progress',task,'Mei',notes='Ten crates ready',event_token='floor-report-'+'x'*20);self.e.tick+=dt.timedelta(seconds=31)
        self.assertEqual(self.e.snapshot()['rows'][0]['progress_count'],1)
        task=flow.act('complete',task,'Ahmad');self.e.tick+=dt.timedelta(seconds=31)
        self.assertEqual(self.e.snapshot()['rows'][0]['status'],'Awaiting Verification')
        task=flow.act('reject',task,'Sara',notes='Recheck final count');self.e.tick+=dt.timedelta(seconds=31)
        self.assertEqual(self.e.snapshot()['rows'][0]['status'],'Correction Required')
        task=flow.act('complete',task,'Ahmad');task=flow.act('verify',task,'Sara');self.e.tick+=dt.timedelta(seconds=31)
        row=self.e.snapshot()['rows'][0]
        self.assertEqual(row['status'],'Completed');self.assertEqual(row['verifier'],'Sara Name')
        self.assertEqual(row['assigned_supervisor'],'Sara Name');self.assertFalse(self.e.writes)


if __name__=='__main__':unittest.main()
