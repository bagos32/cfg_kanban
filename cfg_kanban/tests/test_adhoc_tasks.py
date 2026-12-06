"""Real ad hoc services/lifecycle with transactional row-lock and private-media doubles.

No ERPNext site, S3 bucket or physical device is connected. Native MariaDB lock
behavior and phone/tablet capture remain explicit site acceptance checks.
"""
import copy
import datetime as dt
import hashlib
import importlib.util
import json
import sys
import threading
import types
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from cfg_kanban.tests.test_vehicle_overview import Row, load

ROOT = Path(__file__).resolve().parents[1]
NOW = dt.datetime(2026, 12, 5, 14)


class Child(Row):
    def as_dict(self):return dict(self)


class Doc(Row):
    def __init__(self, fixture, **data):
        super().__init__(data); object.__setattr__(self, 'fixture', fixture)
    def __deepcopy__(self, memo):
        return Doc(self.fixture, **copy.deepcopy(dict(self), memo))
    def as_dict(self):return copy.deepcopy(dict(self))
    def set(self, name, value):self[name] = [Child(row) for row in value] if isinstance(value, list) else value
    def append(self, name, value):self.setdefault(name, []).append(Child(value))
    def is_new(self):return not self.fixture.exists(self.doctype, self.get('name'))
    def save(self, **kwargs):
        if self.doctype == 'CFG Kanban Task':self.fixture.tasks.validate_task(self)
        if not self.get('name'):self.name = 'KTASK-' + str(len(self.fixture.data.get(self.doctype, {}))+1)
        self.modified = NOW + dt.timedelta(microseconds=self.fixture.serial)
        self.fixture.serial += 1
        self.fixture.data.setdefault(self.doctype, {})[self.name] = copy.deepcopy(self)
        return self
    def check_permission(self, right):return None


class AdHocFixture(unittest.TestCase):
    def setUp(self):
        self.data = {};self.serial = 1;self.events = [];self.locks = {};self.local = threading.local()
        self.f = types.ModuleType('frappe');self.f.PermissionError = PermissionError;self.f.ValidationError = ValueError
        self.f.session = Row(user='terminal@example.test');self.f._dict = Row
        self.f.get_doc = self.get_doc;self.f.get_all = self.get_all;self.f.parse_json = lambda x:json.loads(x) if isinstance(x, str) else x
        self.f.as_json = lambda x:json.dumps(x,default=str);self.f.only_for = lambda *a:None
        self.f.whitelist = lambda *a,**k:lambda fn:fn
        self.f.throw = lambda msg,exc=ValueError:(_ for _ in ()).throw(exc(msg))
        self.f.permissions = Row(get_user_permissions=lambda user:{'Company':[]},get_allowed_docs_for_doctype=lambda rows,doctype:rows)
        self.f.db = Row(get_value=self.get_value,exists=self.exists,count=lambda doctype,filters:len(self.get_all(doctype,filters=filters)),sql=self.sql,escape=lambda x:"'"+str(x).replace("'","''")+"'")
        self.f.get_roles = lambda user=None:['Kanban Terminal'];self.f.utils=Row(now_datetime=lambda:NOW)
        util = types.ModuleType('frappe.utils');util.cint=lambda x:int(x or 0);util.flt=lambda x:float(x or 0);util.get_datetime=lambda x:x if isinstance(x,dt.datetime) else dt.datetime.fromisoformat(str(x));util.now_datetime=lambda:NOW
        auth=types.ModuleType('cfg_kanban.services.operator_auth');auth.require_operator=self.auth
        identity=types.ModuleType('cfg_kanban.services.idempotency');identity.canonical_key=self.key
        events=types.ModuleType('cfg_kanban.services.events');events.record=lambda kind,**kw:self.events.append((kind,kw))
        authority=types.ModuleType('cfg_kanban.services.authority');authority.has_authority_role=lambda *a,**k:True;authority.resolve_authorities=lambda *a,**k:dict(roles=[])
        modules={'frappe':self.f,'frappe.utils':util,auth.__name__:auth,identity.__name__:identity,events.__name__:events,authority.__name__:authority}
        p=patch.dict(sys.modules,modules);p.start();self.addCleanup(p.stop)
        self.assignments=self.module('task_assignments')
        import cfg_kanban.services as package
        p=patch.object(package,'task_assignments',self.assignments,create=True);p.start();self.addCleanup(p.stop)
        self.tasks=self.module('adhoc_tasks');self.access=self.module('task_access')
        self.media=types.ModuleType('cfg_kanban.services.media');self.media.create_upload_url=self.upload
        self.media._get=lambda id:next(row for row in self.get_all('CFG Kanban Media') if row.media_id==id)
        def gallery(doctype,name,**kwargs):
            rows=self.get_all('CFG Kanban Media',filters={'reference_doctype':doctype,'reference_name':name,'status':['in',kwargs.get('statuses',['available'])]})
            for row in rows:
                details=json.loads(row.extensions_json)['cfg_kanban'];row.evidence_kind=details['evidence_kind'];row.report_key=details.get('report_key')
            return rows
        self.media.list_reference_media=gallery
        self.media.confirm_upload=self.confirm;self.media.create_view_url=lambda id,**kw:dict(url='https://private.invalid/'+id)
        self.media.delete_object=self.archive
        import cfg_kanban.services as package
        for name,value in [('media',self.media),('adhoc_tasks',self.tasks),('task_access',self.access)]:
            p=patch.dict(sys.modules,{'cfg_kanban.services.'+name:value});p.start();self.addCleanup(p.stop)
            p=patch.object(package,name,value,create=True);p.start();self.addCleanup(p.stop)
        self.pictures=self.module('adhoc_task_media')
        p=patch.object(package,'adhoc_task_media',self.pictures,create=True);p.start();self.addCleanup(p.stop)
        forms=self.module('dynamic_forms')
        common=dict(frappe=self.f,json=json,cint=util.cint,get_datetime=util.get_datetime,now_datetime=lambda:NOW,task_assignments=self.assignments,
            require_operator=self.auth,record=events.record,canonical_key=self.key,
            standalone_definitions=lambda *a:[],validate_values=forms.validate_values,normalized_values=forms.normalized_values,
            visible_definitions=forms.visible_definitions,assert_responsibility=self.access.assert_responsibility,
            assert_service_task_access=self.access.assert_service_task_access,
            assert_service_task_execution_access=self.access.assert_service_task_execution_access,
            resolve_for_task_event=lambda *a:None,apply_required_gate=lambda task,status,**kw:task.update(status=status),cancel_task_action=lambda *a:None)
        self.lifecycle=load('services/standalone_tasks.py',common)
        self.api=load('api/task.py',dict(frappe=self.f,hashlib=hashlib,cint=util.cint,now_datetime=lambda:NOW,task_assignments=self.assignments,
            require_operator=self.auth,**{name:getattr(self.access,name) for name in ('assert_service_task_access',
                'assert_service_task_execution_access','can_access_service_task','can_assist_service_task',
                'can_view_service_task','can_view_all_service_tasks','responsibility_names','workstation_allowed')},
            task_form=self.lifecycle['task_form'],list_reference_media=lambda *a,**kw:[]))
        self.add('CFG Kanban Responsibility','Floor')
        for employee,role in [('Sara','Supervisor'),('Ahmad','Operator'),('Mei','Operator'),('Ali','Operator'),('Outsider','Operator')]:
            self.add('Employee',employee,employee_name=employee+' Name',company='B' if employee=='Outsider' else 'A',status='Active')
            self.add('CFG Kanban Operator Profile',employee,employee=employee,active=1,kanban_role=role,
                responsibilities=[Row(responsibility='Floor')],allowed_workstations=[],can_start=1,can_complete=1,can_verify_tasks=role=='Supervisor',view_all_responsibilities=0)
        self.card=self.add('CFG Kanban Card','CARD',card_number='ADHOC-01',card_type='Task Card',adhoc_enabled=1,active=1,blocked=0,
            company='A',workstation=None,adhoc_launch_authority=None,adhoc_launch_responsibility='Floor',adhoc_default_responsibility='Floor',adhoc_active_limit=5,
            adhoc_instruction_photos=2,adhoc_progress_photos=2,adhoc_photo_max_mb=5,adhoc_verification_required=0,adhoc_reporting_presets=[])
    def module(self,name):
        fullname='cfg_kanban.services.'+name;old=sys.modules.get(fullname)
        spec=importlib.util.spec_from_file_location(fullname,ROOT/'services'/(name+'.py'));module=importlib.util.module_from_spec(spec);sys.modules[fullname]=module;spec.loader.exec_module(module)
        self.addCleanup(lambda:sys.modules.__setitem__(fullname,old) if old else sys.modules.pop(fullname,None))
        return module
    @staticmethod
    def key(*args):return hashlib.sha256(json.dumps(args,sort_keys=True,default=str).encode()).hexdigest()
    def add(self,doctype,name,**values):
        doc=Doc(self,doctype=doctype,name=name,modified=NOW,**values);self.data.setdefault(doctype,{})[name]=copy.deepcopy(doc);return doc
    def exists(self,doctype,name):
        return bool(self.get_all(doctype,filters=name)) if isinstance(name,dict) else name in self.data.get(doctype,{})
    def get_doc(self,doctype,name=None,for_update=False):
        if isinstance(doctype,dict):
            data=dict(execution_values=[],adhoc_helpers=[],adhoc_updates=[],checklist_evidence=[],task_schedule=None,
                started_on=None,completed_on=None,doctype_action_profile=None,doctype_action_trigger=None,doctype_action_run=None,
                doctype_action_required=0,progress_count=0);data.update(doctype);return Doc(self,**data)
        if for_update:
            lock=self.locks.setdefault((doctype,name),threading.RLock());lock.acquire();self.local.held=getattr(self.local,'held',[])+[lock]
        return copy.deepcopy(self.data[doctype][name])
    def get_value(self,doctype,filters,field='name',**kwargs):
        rows=self.get_all(doctype,filters=filters if isinstance(filters,dict) else {'name':filters})
        if not rows:return None
        if isinstance(field,list):return Row({name:rows[0].get(name) for name in field})
        return rows[0].get(field)
    def get_all(self,doctype,filters=None,fields=None,pluck=None,**kwargs):
        def matches(row):
            for name,value in (filters or {}).items():
                actual=row.get(name)
                if isinstance(value,(tuple,list)):
                    op,target=value
                    if op=='in' and actual not in target:return False
                    if op=='not in' and actual in target:return False
                    if op=='is' and target=='set' and not actual:return False
                elif actual!=value:return False
            return True
        rows=[copy.deepcopy(row) for row in self.data.get(doctype,{}).values() if matches(row)]
        return [row.get(pluck) for row in rows] if pluck else [Row({key:row.get(key) for key in fields}) for row in rows] if fields else rows
    def sql(self,query,args,**kwargs):
        self.assertIn('FOR UPDATE',query)
        self.assertTrue(self.locks[('CFG Kanban Card',args[0])]._is_owned())
        return self.get_all('CFG Kanban Task',filters={'adhoc_card':args[0],'status':['not in',args[1:]]},fields=['name'])
    @contextmanager
    def transaction(self):
        try:yield
        finally:
            for lock in reversed(getattr(self.local,'held',[])):lock.release()
            self.local.held=[]
    def auth(self,token,action=None,**kwargs):
        profile=self.get_doc('CFG Kanban Operator Profile',token)
        if not profile.active:raise PermissionError('Inactive operator')
        if action and not profile.get({'task_start':'can_start','task_complete':'can_complete','task_verify':'can_verify_tasks'}[action]):raise PermissionError('Action flag denied')
        return profile,Row(name='SESSION-'+token,terminal_user='terminal@example.test')
    def draft(self,title='Task A',owner='Ahmad',helpers=None,due='2026-12-05 15:00:00',token=None,**values):
        data=dict(task_name=title,brief='Prepare 20 crates for loading; leave counted crates ready at bay two.',
            safety='Wear safety shoes and keep the loading lane clear.',prerequisites='Check clean crates and the picking list.',
            handover='Leave counted crates in bay two and notify the supervisor.',
            assigned_employee=owner,helpers=['Mei'] if helpers is None else helpers,responsible_role='Floor',due_on=due)
        data.update(values)
        with self.transaction():result=self.tasks.save_draft('CARD',data,token or (title+'-'*20),'Sara')
        return self.get_doc('CFG Kanban Task',result['task'])
    def publish(self,task):
        with self.transaction():self.tasks.publish(task.name,'Sara',str(task.modified))
        return self.get_doc('CFG Kanban Task',task.name)
    def act(self,kind,task,employee,**kwargs):
        with self.transaction():return self.lifecycle[kind+'_task'](task.name,employee,**kwargs)
    def upload(self,doctype,name,filename,mime,size,kind,key,**kwargs):
        previous=self.get_value('CFG Kanban Media',{'upload_idempotency_key':key})
        if previous:return dict(media_id=previous,already_available=False)
        id='MEDIA-'+str(len(self.data.get('CFG Kanban Media',{}))+1)
        self.add('CFG Kanban Media',id,media_id=id,reference_doctype=doctype,reference_name=name,status='pending',content_type=mime,size_bytes=int(size),upload_idempotency_key=key,
            extensions_json=json.dumps(kwargs['extensions']),operator_employee=kwargs['operator_employee'],original_filename=filename)
        return dict(media_id=id,confirmation_token='CONFIRM')
    def confirm(self,id,*args,**kwargs):self.data['CFG Kanban Media'][id].status='available';return dict(media_id=id)
    def archive(self,id,**kwargs):self.data['CFG Kanban Media'][id].status='archived';return dict(media_id=id)
    def picture(self,task,employee='Sara',stage='instruction',report=None,key='image'):
        with self.transaction():return self.pictures.create_upload_url(task.name,stage,'photo.jpg','image/jpeg',100,key,employee,report)


class TestAdHocTasks(AdHocFixture):
    def test_batched_native_list_scope_matches_detail_access_without_per_task_loads(self):
        a=self.publish(self.draft());b=self.publish(self.draft('Other owner',owner='Ali',helpers=[]));draft=self.draft('Private')
        self.data['Employee']['Mei'].user_id='mei@example.test'
        self.data['CFG Kanban Operator Profile']['Mei'].responsibilities=[]
        for task in (a,b,draft):
            for i,helper in enumerate(task.adhoc_helpers):
                self.add('CFG Kanban Task Helper',task.name+'-'+str(i),parent=task.name,parenttype=self.tasks.TASK,parentfield='adhoc_helpers',employee=helper.employee)
        profile=self.auth('Mei')[0]
        expected={task.name for task in (a,b,draft)if self.tasks.access(task,profile,detail=True)}
        reads=[];original=self.f.get_doc
        def read(doctype,*args,**kwargs):
            reads.append(doctype);return original(doctype,*args,**kwargs)
        self.f.get_doc=read
        condition=self.tasks.native_query_conditions('mei@example.test')
        actual={task.name for task in (a,b,draft)if "'"+task.name+"'"in condition}
        self.assertEqual(actual,expected);self.assertNotIn(self.tasks.TASK,reads)
    def test_batched_native_scope_preserves_supervisor_company_workstation_and_draft_rules(self):
        tasks=[self.publish(self.draft()),self.publish(self.draft('Team only',owner='Ali',helpers=[])),self.draft('Private')]
        foreign=self.add(self.tasks.TASK,'FOREIGN',adhoc_card='CARD',company='B',responsible_role='Floor',workstation='BAY',status='Assigned',assigned_employee='Outsider',adhoc_helpers=[])
        tasks.append(foreign)
        for task in tasks:
            for i,helper in enumerate(task.adhoc_helpers):
                self.add('CFG Kanban Task Helper',task.name+'-'+str(i),parent=task.name,parenttype=self.tasks.TASK,parentfield='adhoc_helpers',employee=helper.employee)
        for employee in ('Sara','Ahmad','Mei','Outsider'):
            self.data['Employee'][employee].user_id=employee+'@example.test'
            for restricted in (False,True):
                with self.subTest(employee=employee,restricted=restricted):
                    self.f.permissions.get_user_permissions=lambda user:{'Company':['B']if restricted else[]}
                    profile=self.auth(employee)[0]
                    expected={t.name for t in tasks if self.tasks.access(t,profile,detail=True)}
                    condition=self.tasks.native_query_conditions(employee+'@example.test')
                    self.assertEqual({t.name for t in tasks if "'"+t.name+"'"in condition},expected)
        self.f.permissions.get_user_permissions=lambda user:{'Company':[]}
        self.data['CFG Kanban Operator Profile']['Mei'].allowed_workstations=[Row(workstation='OTHER')]
        self.data[self.tasks.TASK][tasks[0].name].workstation='BAY'
        self.assertNotIn("'"+tasks[0].name+"'",self.tasks.native_query_conditions('Mei@example.test'))

    def test_incomplete_briefing_saves_privately_but_each_field_blocks_publication(self):
        mapping={'brief':'adhoc_brief','safety':'adhoc_safety','prerequisites':'adhoc_prerequisites','handover':'adhoc_handover'}
        for field,stored in mapping.items():
            with self.subTest(field=field):
                task=self.draft('Missing '+field,**{field:'  \n '})
                self.assertEqual(task.get(stored),'');self.assertEqual(task.status,self.tasks.DRAFT)
                before=len(self.events)
                with self.assertRaisesRegex(ValueError,'Complete before publishing'):self.publish(task)
                self.assertEqual(len(self.events),before)
                self.assertEqual(self.get_doc(self.tasks.TASK,task.name).status,self.tasks.DRAFT)
                self.assertFalse(self.api['get_open_tasks']('Ahmad'))
        all_blank=self.draft('Incomplete',brief='',safety='',prerequisites='',handover='')
        data=dict(task_name=all_blank.task_name,brief='Why: meet the order. What: pack 20 crates. Result: checked crates ready.',
            safety='Keep the lane clear.',prerequisites='Confirm the picking list.',handover='Notify dispatch.',
            assigned_employee='Ahmad',helpers=['Mei'],responsible_role='Floor')
        with self.transaction():self.tasks.save_draft('CARD',data,'edit-'+'x'*20,'Sara',str(all_blank.modified),all_blank.name)
        published=self.publish(self.get_doc(self.tasks.TASK,all_blank.name))
        self.assertEqual(published.status,'Assigned')
        self.assertIn('<h4>Task & Briefing</h4>',published.instructions)
        for field,stored in mapping.items():self.assertEqual(published.get(stored),data[field])

    def test_named_helper_without_team_or_start_right_can_only_view_and_report_after_start(self):
        helper=self.data['CFG Kanban Operator Profile']['Mei'];helper.responsibilities=[];helper.can_start=0
        task=self.publish(self.draft());profile=self.auth('Mei')[0]
        row=self.tasks.projection(task,profile)
        self.assertEqual(row.assignment_role,'Helper');self.assertTrue(row.directly_assigned)
        self.assertTrue(row.can_view_detail);self.assertTrue(row.can_progress)
        self.assertFalse(row.can_operate);self.assertFalse(row.can_complete)
        self.assertEqual(self.api['get_open_tasks']('Mei')[0].name,task.name)
        self.assertEqual(self.tasks.get_assignment(task.name,'Mei')['task']['name'],task.name)
        for action in ('start','complete'):
            with self.subTest(action=action),self.assertRaises(PermissionError):self.act(action,task,'Mei')
        with self.assertRaisesRegex(ValueError,'progress cannot'):self.act('progress',task,'Mei',event_token='early-'+'x'*20)
        helper.can_start=1
        with self.assertRaises(PermissionError):self.act('start',task,'Mei')
        helper.can_start=0
        task=self.act('start',task,'Ahmad');token='helper-report-'+'x'*20
        self.assertEqual(self.api['get_task_form'](task.name,'Progress','Mei')['task']['name'],task.name)
        photo=self.picture(task,'Mei','progress',token)
        with self.transaction():self.pictures.confirm_upload(task.name,photo['media_id'],'CONFIRM','Mei')
        task=self.act('progress',task,'Mei',notes='Ten crates prepared',event_token=token,media_ids=[photo['media_id']])
        self.assertEqual(task.assigned_employee,'Ahmad');self.assertEqual(task.adhoc_updates[0].employee,'Mei')
        self.assertIn(photo['media_id'],self.pictures.view(task.name,photo['media_id'],'Mei')['url'])
        generic=load('api/media.py',dict(frappe=self.f,require_operator=self.auth))['_authorize_task']
        self.assertEqual(generic(task.name,'Mei','task_complete')[1].employee,'Mei')
        for stage in ('Start','Complete'):
            with self.subTest(stage=stage),self.assertRaises(PermissionError):self.api['get_task_form'](task.name,stage,'Mei')
        with self.transaction():self.tasks.reassign(task.name,'Ahmad',[],'Helper reassigned',str(task.modified),'Sara')
        self.assertFalse(self.api['get_open_tasks']('Mei'))
        for action in ('view','progress','media'):
            with self.subTest(action=action),self.assertRaises(PermissionError):self.tasks.assert_action(self.get_doc(self.tasks.TASK,task.name),profile,action)
        with self.assertRaises(PermissionError):self.pictures.view(task.name,photo['media_id'],'Mei')

    def test_helper_choices_allow_another_team_but_preserve_owner_company_and_workstation_scope(self):
        self.data['CFG Kanban Operator Profile']['Mei'].responsibilities=[]
        task=self.publish(self.draft(helpers=[]))
        choices=self.tasks.team_context(task.name,'Sara')
        self.assertIn('Mei',[person['employee'] for person in choices['people']])
        with self.transaction():self.tasks.reassign(task.name,'Ahmad',['Mei'],'Add loading helper',str(task.modified),'Sara')
        self.assertEqual(self.tasks.member(self.get_doc(self.tasks.TASK,task.name),self.auth('Mei')[0]),'Helper')
        with self.assertRaisesRegex(PermissionError,'operator in charge'):self.draft('Invalid owner',owner='Mei',helpers=[])
        self.data['CFG Kanban Operator Profile']['Mei'].allowed_workstations=[Row(workstation='OTHER')]
        self.data[self.tasks.CARD]['CARD'].workstation='BAY'
        with self.assertRaisesRegex(PermissionError,'workstation'):self.draft('Wrong workstation')
        self.assertFalse(self.tasks.access(self.get_doc(self.tasks.TASK,task.name),self.auth('Outsider')[0]))

    def test_older_published_task_with_optional_instructions_keeps_its_lifecycle(self):
        task=self.publish(self.draft())
        for field in ('adhoc_brief','adhoc_safety','adhoc_prerequisites','adhoc_handover'):
            self.data[self.tasks.TASK][task.name][field]=''
        before=len(self.events)
        self.assertEqual(self.publish(task).status,'Assigned');self.assertEqual(len(self.events),before)
        task=self.act('start',task,'Ahmad')
        self.assertEqual(self.act('complete',task,'Ahmad').status,'Completed')

    def test_card_limits_accept_native_numeric_defaults_and_reject_invalid_values(self):
        card=self.get_doc(self.tasks.CARD,'CARD');card.adhoc_company='A';card.adhoc_workstation=None
        for key in ('adhoc_active_limit','adhoc_instruction_photos','adhoc_progress_photos','adhoc_photo_max_mb'):
            card[key]=str(card[key])
        self.tasks.validate_card(card)
        self.assertIsInstance(card.adhoc_active_limit,int)
        for value in ('0','101','1.5','nan','bad'):
            card.adhoc_active_limit=value
            with self.subTest(value=value),self.assertRaises(ValueError):self.tasks.validate_card(card)
        self.assertIsNone(self.tasks.native_has_permission(None,'read'))

    def test_draft_is_private_publish_assigned_and_same_team_parallel_jobs(self):
        a=self.draft();self.assertEqual(a.status,self.tasks.DRAFT)
        self.assertFalse(self.tasks.access(a,self.auth('Ahmad')[0]));self.assertFalse(self.tasks.access(a,self.auth('Mei')[0]))
        a=self.publish(a);b=self.publish(self.draft('Task B',due='2026-12-05 17:00:00'))
        self.assertEqual(a.assigned_employee,b.assigned_employee);self.assertNotEqual(a.name,b.name)
        self.assertEqual(a.status,'Assigned');self.assertEqual(a.adhoc_helpers[0].employee_name,'Mei Name')
    def test_duplicate_draft_and_publish_preserve_one_assignment_and_audit(self):
        a=self.draft();again=self.draft();self.assertEqual(a.name,again.name)
        self.publish(a);before=len(self.events);self.publish(a)
        self.assertEqual(len(self.events),before);self.assertEqual(len(self.data[self.tasks.TASK]),1)
    def test_ad_hoc_disposition_requires_a_scoped_supervisor(self):
        a=self.publish(self.draft())
        self.data['CFG Kanban Operator Profile']['Mei'].kanban_role='Development Proxy'
        with self.assertRaises(PermissionError):self.act('disposition',a,'Mei',disposition='Cancelled',reason='Test')
        self.assertEqual(self.act('disposition',a,'Sara',disposition='Cancelled',reason='No longer needed').status,'Cancelled')

    def test_supervisor_can_cancel_an_unpublished_draft_without_using_a_slot(self):
        a=self.draft()
        self.assertEqual(self.act('disposition',a,'Sara',disposition='Cancelled',reason='Mistaken draft').status,'Cancelled')
        with self.transaction():self.assertEqual(len(self.tasks._active(self.tasks._card('CARD',self.auth('Sara')[0],lock=True))),0)
        with self.assertRaisesRegex(ValueError,'closed without publication'):
            with self.transaction():self.tasks.publish(a.name,'Sara',str(a.modified))

    def test_publish_requires_the_reviewed_draft_revision(self):
        a=self.draft()
        with self.assertRaisesRegex(ValueError,'Draft changed'):
            with self.transaction():self.tasks.publish(a.name,'Sara','stale-revision')
        self.assertEqual(a.status,self.tasks.DRAFT)
        self.assertEqual(self.publish(a).status,'Assigned')

    def test_helper_starts_and_reports_but_cannot_complete_owner_unchanged(self):
        a=self.publish(self.draft());a=self.act('start',a,'Mei')
        self.assertEqual((a.started_by,a.assigned_employee),('Mei','Ahmad'))
        a=self.act('progress',a,'Mei',notes='Ten crates ready',event_token='PROGRESS-'+'x'*20)
        self.assertEqual(a.progress_count,1);self.assertEqual(a.adhoc_updates[0].employee,'Mei')
        with self.assertRaises(PermissionError):self.act('complete',a,'Mei')
        self.assertEqual(self.act('complete',a,'Ahmad').status,'Completed')
    def test_progress_does_not_require_helpers_completion_flag_and_is_idempotent(self):
        self.data['CFG Kanban Operator Profile']['Mei'].can_complete=0
        a=self.act('start',self.publish(self.draft()),'Mei');token='REPORT-'+'a'*20
        self.act('progress',a,'Mei',notes='Working',event_token=token)
        again=self.act('progress',a,'Mei',notes='Working',event_token=token)
        self.assertEqual(again.progress_count,1);self.assertEqual(len(again.adhoc_updates),1)
        with self.assertRaisesRegex(ValueError,'different details'):self.act('progress',a,'Mei',notes='Changed',event_token=token)
    def test_team_has_summary_without_actions_or_detailed_evidence(self):
        a=self.publish(self.draft());ali=self.auth('Ali')[0]
        row=self.tasks.projection(a,ali);self.assertTrue(row.monitor_only);self.assertEqual(row.assignment_role,'Team member')
        self.assertNotIn('adhoc_brief',row);self.assertNotIn('last_progress_summary',row)
        for action in ('start','progress','complete','view','media'):
            with self.subTest(action=action),self.assertRaises(PermissionError):self.tasks.assert_action(a,ali,action)
    def test_company_scope_does_not_follow_view_all_or_direct_assignment(self):
        a=self.publish(self.draft());p=self.auth('Outsider')[0];p.view_all_responsibilities=1
        self.assertFalse(self.tasks.access(a,p));a.assigned_employee='Outsider';self.assertFalse(self.tasks.access(a,p))
    def test_owner_and_helpers_must_be_distinct_active_in_scope(self):
        for helpers in (['Mei','Mei'],['Ahmad'],['Outsider']):
            with self.subTest(helpers=helpers),self.assertRaises((ValueError,PermissionError)):self.draft(helpers=helpers)
        self.data['CFG Kanban Operator Profile']['Mei'].active=0
        with self.assertRaises(ValueError):self.draft()
    def test_supervisor_completion_needs_started_task_and_reason(self):
        a=self.publish(self.draft())
        with self.assertRaisesRegex(ValueError,'Start'):self.act('complete',a,'Sara',notes='Covering operator')
        a=self.act('start',a,'Mei')
        with self.assertRaisesRegex(ValueError,'reason'):self.act('complete',a,'Sara')
        a=self.act('complete',a,'Sara',notes='Operator reassigned; work checked')
        self.assertEqual(a.completed_by,'Sara');self.assertEqual(a.assigned_employee,'Ahmad')
    def test_awaiting_verification_and_correction_hold_slot_completed_frees_only_one(self):
        self.data[self.tasks.CARD]['CARD'].adhoc_active_limit=2
        a=self.publish(self.draft());b=self.publish(self.draft('Task B'));c=self.draft('Task C')
        for status in ('Awaiting Verification','Correction Required'):
            self.data[self.tasks.TASK][a.name].status=status
            with self.assertRaisesRegex(ValueError,'slots'):self.publish(c)
        self.data[self.tasks.TASK][a.name].status='Completed';self.publish(c)
        self.assertEqual(self.get_doc(self.tasks.TASK,b.name).status,'Assigned')
    def test_two_concurrent_supervisors_cannot_publish_above_limit(self):
        self.data[self.tasks.CARD]['CARD'].adhoc_active_limit=1
        a=self.draft();b=self.draft('Task B');results=[];barrier=threading.Barrier(2)
        def work(task):
            barrier.wait()
            try:self.publish(task);results.append('Published')
            except ValueError:results.append('Full')
        threads=[threading.Thread(target=work,args=(task,)) for task in (a,b)]
        for thread in threads:thread.start()
        for thread in threads:thread.join(5);self.assertFalse(thread.is_alive())
        self.assertEqual(sorted(results),['Full','Published'])
    def test_reassignment_revokes_helper_on_next_request_and_is_audited(self):
        a=self.publish(self.draft());a=self.act('start',a,'Mei')
        with self.transaction():self.tasks.reassign(a.name,'Ahmad',[],'Helper moved to loading',str(a.modified),'Sara')
        with self.assertRaises(PermissionError):self.act('progress',a,'Mei',event_token='x'*20)
        self.assertEqual(self.events[-1][0],'Ad Hoc Task Reassigned')
    def test_native_write_and_direct_flag_spoof_are_denied(self):
        a=self.publish(self.draft());a.flags=Row(cfg_adhoc=True)
        with self.assertRaises(PermissionError):a.save(ignore_permissions=True)
        a.adhoc_card=None
        with self.assertRaises(PermissionError):a.save(ignore_permissions=True)
    def test_instruction_photo_limit_preview_remove_and_publish_gating(self):
        a=self.draft();first=self.picture(a,key='one');self.picture(a,key='two')
        with self.assertRaisesRegex(ValueError,'limit'):self.picture(a,key='three')
        with self.assertRaisesRegex(ValueError,'picture'):self.publish(a)
        with self.transaction():self.pictures.archive(a.name,'MEDIA-2','Sara');self.pictures.confirm_upload(a.name,first['media_id'],'CONFIRM','Sara')
        a=self.publish(a)
        self.assertIn(first['media_id'],self.pictures.view(a.name,first['media_id'],'Mei')['url'])
        with self.assertRaises(PermissionError):self.pictures.view(a.name,first['media_id'],'Ali')
        with self.assertRaises(PermissionError):self.pictures.archive(a.name,first['media_id'],'Sara')
    def test_progress_photos_bind_exact_task_author_and_report_and_become_immutable(self):
        a=self.publish(self.draft());token='PHOTO-'+'x'*20
        with self.assertRaises(ValueError):self.picture(a,'Mei','progress',token)
        a=self.act('start',a,'Mei');photo=self.picture(a,'Mei','progress',token)
        with self.transaction():self.pictures.confirm_upload(a.name,photo['media_id'],'CONFIRM','Mei')
        with self.assertRaises(PermissionError):self.act('progress',a,'Ahmad',notes='wrong author',event_token=token,media_ids=[photo['media_id']])
        a=self.act('progress',a,'Mei',notes='Working',event_token=token,media_ids=[photo['media_id']])
        self.assertEqual(json.loads(a.adhoc_updates[0].media_ids),[photo['media_id']])
        with self.assertRaises(PermissionError):self.pictures.archive(a.name,photo['media_id'],'Mei')
    def test_audio_and_oversized_pictures_are_refused(self):
        a=self.draft()
        for mime,size in [('audio/webm',100),('image/jpeg',11*1024*1024)]:
            with self.subTest(mime=mime),self.transaction(),self.assertRaises(ValueError):
                self.pictures.create_upload_url(a.name,'instruction','clip.webm',mime,size,'key','Sara')
    def test_acceptance_due_order_owner_helper_and_team_only_summary(self):
        a=self.publish(self.draft());b=self.publish(self.draft('Task B',due='2026-12-05 17:00:00'))
        c=self.publish(self.draft('Task C',owner='Ali',helpers=[],due='2026-12-05 13:00:00'))
        d=self.publish(self.draft('Undated',due=None))
        for employee in ('Ahmad','Mei'):
            rows=self.api['get_open_tasks'](employee)
            self.assertEqual([row.name for row in rows],[a.name,b.name,d.name,c.name])
            self.assertEqual(rows[0].assignment_role,'Owner' if employee=='Ahmad' else 'Helper')
            self.assertEqual(rows[-1].assignment_role,'Team member');self.assertTrue(rows[-1].overdue)
        self.assertFalse(self.api['get_open_tasks']('Outsider'))
    def test_direct_task_api_forms_and_history_deny_team_only_reader(self):
        a=self.publish(self.draft())
        for stage in ('Start','Progress','Complete','Verify'):
            with self.subTest(stage=stage),self.assertRaises((ValueError,PermissionError)):
                self.api['get_task_form'](a.name,stage,'Ali')
        with self.assertRaises(PermissionError):self.api['get_task_progress'](a.name,'Ali')
        with self.assertRaises(PermissionError):self.tasks.get_assignment(a.name,'Ali')
    def test_reporting_snapshot_survives_preset_edits_and_preserves_correction_verification(self):
        field=Row(field_key='crates',label='Crates prepared',field_type='Int',mandatory=1,definition_scope='Standalone Task',capture_on='Progress')
        self.add('CFG Kanban Task Schedule','PRESET',active=1,company='A',task_field_definitions=[field],checklist='',require_supervisor_verification=1)
        self.data[self.tasks.CARD]['CARD'].adhoc_reporting_presets=[Row(task_schedule='PRESET')]
        a=self.publish(self.draft(reporting_preset='PRESET'));a=self.act('start',a,'Mei')
        self.data['CFG Kanban Task Schedule']['PRESET'].task_field_definitions[0].label='Changed after publish'
        self.assertEqual(self.tasks.definitions(a,'Progress')[0].label,'Crates prepared')
        with self.assertRaisesRegex(ValueError,'mandatory Progress'):self.act('complete',a,'Ahmad')
        a=self.act('progress',a,'Mei',values=[dict(field_key='crates',value=20)],event_token='x'*20)
        a=self.act('complete',a,'Ahmad');self.assertEqual(a.status,'Awaiting Verification')
        a=self.act('reject',a,'Sara',notes='Check loading bay count');self.assertEqual(a.status,'Correction Required')
        with self.assertRaises(PermissionError):self.act('complete',a,'Mei')
        a=self.act('complete',a,'Ahmad');self.assertEqual(a.status,'Awaiting Verification')
        self.assertEqual(self.act('verify',a,'Sara').status,'Completed')
    def test_duplicate_publish_requests_at_same_time_append_one_publication(self):
        a=self.draft();before=len(self.events);barrier=threading.Barrier(2);errors=[]
        def work():
            barrier.wait()
            try:self.publish(a)
            except Exception as exc:errors.append(exc)
        threads=[threading.Thread(target=work) for _ in range(2)]
        for thread in threads:thread.start()
        for thread in threads:thread.join(5);self.assertFalse(thread.is_alive())
        self.assertFalse(errors);self.assertEqual(len(self.events)-before,1)
    def test_inactive_member_and_reassigned_media_access_are_rechecked(self):
        a=self.draft();photo=self.picture(a)
        with self.transaction():self.pictures.confirm_upload(a.name,photo['media_id'],'CONFIRM','Sara')
        a=self.publish(a)
        with self.transaction():self.tasks.reassign(a.name,'Ahmad',[],'Helper changed',str(a.modified),'Sara')
        with self.assertRaises(PermissionError):self.pictures.view(a.name,photo['media_id'],'Mei')
        self.data['CFG Kanban Operator Profile']['Ahmad'].active=0
        with self.assertRaises(PermissionError):self.act('start',a,'Ahmad')
    def test_direct_assignments_remain_visible_under_an_exact_other_task_filter(self):
        a=self.publish(self.draft());b=self.publish(self.draft('Task B'))
        c=self.publish(self.draft('Team C',owner='Ali',helpers=[]))
        rows=self.api['get_open_tasks']('Mei',scanned_task=c.name)
        self.assertEqual([row.name for row in rows],[a.name,b.name,c.name])
    def test_exact_closed_task_scan_reopens_only_its_scoped_completion_audit(self):
        a=self.act('start',self.publish(self.draft()),'Mei')
        self.act('complete',a,'Ahmad')
        self.assertFalse(any(row.name==a.name for row in self.api['get_open_tasks']('Ahmad')))
        result=self.api['get_open_tasks']('Ahmad',scanned_task=a.name)
        self.assertEqual(result[0].status,'Completed');self.assertFalse(result[0].can_manage)
        details=self.tasks.get_assignment(a.name,'Sara')
        self.assertEqual(details['actors'][details['task']['started_by']],'Mei Name')
        self.assertEqual(details['actors'][details['task']['completed_by']],'Ahmad Name')
        self.assertEqual(self.api['get_open_tasks']('Outsider',scanned_task=a.name),[])

    def test_private_draft_is_not_exposed_by_an_exact_scan(self):
        a=self.draft()
        self.assertFalse(self.api['get_open_tasks']('Ahmad',scanned_task=a.name))
        self.assertFalse(self.api['get_open_tasks']('Ali',scanned_task=a.name))
    def test_progress_context_resumes_only_its_original_photos_and_reports_recorded_result(self):
        a=self.act('start',self.publish(self.draft()),'Mei');token='original-report-'+'1'*16
        picture=self.picture(a,'Mei','progress',token)
        with self.transaction():self.pictures.confirm_upload(a.name,picture['media_id'],'CONFIRM','Mei')
        with self.transaction():before=self.pictures.progress_context(a.name,token,'Mei')
        self.assertFalse(before['recorded']);self.assertEqual(before['media_ids'],[picture['media_id']])
        self.act('progress',a,'Mei',notes='ready',event_token=token,media_ids=[picture['media_id']])
        with self.transaction():after=self.pictures.progress_context(a.name,token,'Mei')
        self.assertTrue(after['recorded'])
    def test_instruction_gallery_labels_stage_and_cannot_be_removed_after_publication(self):
        a=self.draft();photo=self.picture(a)
        with self.transaction():self.pictures.confirm_upload(a.name,photo['media_id'],'CONFIRM','Sara')
        self.assertTrue(self.pictures.gallery(a.name,'Sara')[0].can_remove)
        a=self.publish(a);gallery=self.pictures.gallery(a.name,'Mei')
        self.assertEqual(gallery[0].evidence_kind,'instruction');self.assertFalse(gallery[0].can_remove)
        self.assertTrue(gallery[0].preview_url.startswith('https://'))


if __name__=='__main__':unittest.main()
