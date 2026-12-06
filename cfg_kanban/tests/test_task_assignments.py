"""Real personnel validation, generation, reassignment and lifecycle; test records only."""
import threading
from unittest.mock import patch

from cfg_kanban.tests.test_adhoc_tasks import AdHocFixture, Doc, NOW, Row


class TaskAssignmentTests(AdHocFixture):
    def setUp(self):
        super().setUp()
        self.add('Employee','Vera',employee_name='Vera Name',company='A',status='Active')
        self.add('CFG Kanban Operator Profile','Vera',employee='Vera',active=1,kanban_role='Supervisor',
                 responsibilities=[Row(responsibility='Floor')],allowed_workstations=[],can_start=1,
                 can_complete=1,can_verify_tasks=1,view_all_responsibilities=0)

    def schedule(self, **values):
        data=dict(active=1,company='A',task_name='Inspect loading bay',task_category='Inspection',
                  trigger_type='Time Interval',overlap_policy='Allow Parallel Occurrences',
                  interval_unit='Hours',interval_value=1,next_due_on=NOW,default_due_hours=1,
                  responsible_role='Floor',assigned_employee=None,assigned_supervisor='Sara',
                  workstation=None,priority='Normal',holiday_policy='Generate Normally',
                  require_supervisor_verification=1)
        data.update(values)
        return self.add('CFG Kanban Task Schedule','SCHEDULE',**data)

    def occurrence(self, **values):
        self.schedule(**values)
        # Exercise actual generator; only storage and date helpers are adapters.
        self.lifecycle.update(add_to_date=lambda value,**kw: value,
                              occurrence_snapshot=lambda schedule:{})
        def insert(document,**kwargs):
            self.assignments.validate_task(document)
            return document.save(**kwargs)
        def db_set(document,values,**kwargs):
            document.update(values);self.data[document.doctype][document.name].update(values)
        with patch.object(Doc,'insert',insert,create=True),patch.object(Doc,'db_set',db_set,create=True):
            return self.lifecycle['create_from_schedule']('SCHEDULE',generation_marker='test-occurrence')

    def test_floating_schedule_requires_supervisor_and_copies_occurrence_snapshot(self):
        task=self.occurrence()
        self.assertIsNone(task.assigned_employee)
        self.assertEqual(task.assigned_supervisor,'Sara')
        self.assertEqual(task.original_assigned_supervisor,'Sara')
        self.assertIsNone(task.original_assigned_employee)
        self.assertEqual(task.personnel_snapshot_on,NOW)
        self.assertEqual(self.events[-1][1]['payload']['assignment']['assigned_supervisor'],'Sara')

    def test_default_owner_copies_without_changing_after_schedule_edits(self):
        task=self.occurrence(assigned_employee='Ahmad')
        self.data['CFG Kanban Task Schedule']['SCHEDULE'].update(assigned_employee='Ali',assigned_supervisor='Vera')
        persisted=self.get_doc(self.tasks.TASK,task.name)
        self.assertEqual((persisted.assigned_employee,persisted.assigned_supervisor),('Ahmad','Sara'))
        self.assertEqual((persisted.original_assigned_employee,persisted.original_assigned_supervisor),('Ahmad','Sara'))

    def test_missing_supervisor_creates_nothing_and_does_not_advance_schedule(self):
        with self.assertRaisesRegex(ValueError,'Follow-up Supervisor'):
            self.occurrence(assigned_supervisor=None)
        self.assertFalse(self.data.get(self.tasks.TASK))
        self.assertEqual(self.data['CFG Kanban Task Schedule']['SCHEDULE'].next_due_on,NOW)

    def test_active_automatic_schedule_save_requires_supervisor_but_reporting_preset_may_stay_blank(self):
        from cfg_kanban.tests.test_service_schedule_overlap import load
        model=load('cfg_kanban/doctype/cfg_kanban_task_schedule/cfg_kanban_task_schedule.py',dict(
            Document=object,frappe=self.f,assert_schedule_binding_authorized=lambda doc:None,
            validate_condition_definitions=lambda rows:None,validate_schedule_binding=lambda doc:None),classes=True)['CFGKanbanTaskSchedule']
        schedule=self.schedule(assigned_supervisor=None);schedule.task_field_definitions=[]
        with self.assertRaisesRegex(ValueError,'Follow-up Supervisor'):model.validate(schedule)
        schedule.trigger_type='Manual Request';model.validate(schedule)
        schedule.trigger_type='Time Interval';schedule.assigned_supervisor='Sara';model.validate(schedule)

    def test_generation_rejects_wrong_role_company_or_inactive_supervisor(self):
        for name in ('Ahmad','Outsider'):
            with self.subTest(name=name),self.assertRaises(ValueError):
                self.assignments.validate(self.schedule(assigned_supervisor=name))
        self.data['CFG Kanban Operator Profile']['Sara'].active=0
        with self.assertRaises(ValueError):self.assignments.validate(self.schedule())

    def test_supervisor_workstation_and_responsibility_scope_are_validated(self):
        self.data['CFG Kanban Operator Profile']['Sara'].allowed_workstations=[Row(workstation='OTHER')]
        with self.assertRaises(ValueError):self.assignments.validate(self.schedule(workstation='BAY'))
        self.data['CFG Kanban Operator Profile']['Sara'].allowed_workstations=[]
        self.data['CFG Kanban Operator Profile']['Sara'].responsibilities=[]
        with self.assertRaises(ValueError):self.assignments.validate(self.schedule())

    def test_ad_hoc_default_supervisor_can_be_selected_and_publish_requires_one(self):
        draft=self.draft(assigned_supervisor='Vera')
        task=self.publish(draft)
        self.assertEqual((task.assigned_supervisor,task.original_assigned_supervisor),('Vera','Vera'))
        blank=self.draft('Missing follow-up',assigned_supervisor=None)
        with self.assertRaisesRegex(ValueError,'Follow-up Supervisor'):self.publish(blank)
        self.assertEqual(self.get_doc(self.tasks.TASK,blank.name).status,self.tasks.DRAFT)

    def test_ad_hoc_launch_defaults_to_launcher_or_configured_named_supervisor(self):
        context=self.tasks.launch_context('Sara','CARD')
        self.assertEqual(context['cards'][0]['default_supervisor'],'Sara')
        self.assertEqual({p['employee']for p in context['supervisors']},{'Sara','Vera'})
        self.data[self.tasks.CARD]['CARD'].adhoc_default_supervisor='Vera'
        self.assertEqual(self.draft().assigned_supervisor,'Vera')

    def test_another_supervisor_reviews_without_replacing_followup_responsibility(self):
        self.data[self.tasks.CARD]['CARD'].adhoc_verification_required=1
        task=self.publish(self.draft(assigned_supervisor='Sara'))
        task=self.act('start',task,'Mei');task=self.act('complete',task,'Ahmad')
        task=self.act('verify',task,'Vera')
        self.assertEqual((task.assigned_employee,task.started_by,task.completed_by,task.verified_by),('Ahmad','Mei','Ahmad','Vera'))
        self.assertEqual((task.assigned_supervisor,task.original_assigned_supervisor),('Sara','Sara'))
        self.assertEqual(self.events[-1][1]['operator'],'Vera')
        self.assertEqual(self.events[-1][1]['payload']['assignment']['assigned_supervisor'],'Sara')

    def test_floating_task_visible_to_team_and_supervisor_before_start(self):
        task=self.occurrence()
        for employee in ('Ahmad','Mei','Sara','Vera'):
            with self.subTest(employee=employee):
                self.assertTrue(self.access.can_view_service_task(task,self.auth(employee)[0]))
        self.assertFalse(self.assignments.can_monitor(task,self.auth('Outsider')[0]))
        self.assertFalse(self.access.can_access_service_task(task,self.auth('Outsider')[0]))
        self.assertFalse(self.access.can_view_service_task(task,self.auth('Outsider')[0]))
        self.assertEqual(self.api['get_open_tasks']('Outsider',scanned_task=task.name),[])
        self.assertTrue(self.assignments.can_monitor(task,self.auth('Sara')[0]))
        self.assertFalse(self.assignments.can_manage(task,self.auth('Ahmad')[0]))

    def test_current_company_restrictions_also_apply_to_owner_and_supervisor_assistance(self):
        task=self.occurrence(assigned_employee='Ahmad')
        self.data['Employee']['Ahmad'].company='B'
        self.assertFalse(self.access.can_access_service_task(task,self.auth('Ahmad')[0]))
        task.started_on=NOW;task.status='In Progress'
        outsider=self.auth('Outsider')[0];outsider.kanban_role='Supervisor'
        self.assertFalse(self.access.can_assist_service_task(task,outsider))
        self.f.permissions.get_user_permissions=lambda user:{'Company':['B']}
        self.assertFalse(self.access.can_view_service_task(task,self.auth('Sara')[0]))

    def test_pending_panel_shows_floating_task_and_both_assignment_labels_before_start(self):
        task=self.occurrence()
        for actor in ('Ahmad','Sara'):
            rows=self.api['get_open_tasks'](actor)
            row=next(row for row in rows if row.name==task.name)
            self.assertEqual(row.assigned_operator_name,'Unassigned')
            self.assertEqual(row.assigned_supervisor_name,'Sara Name')
            self.assertEqual(row.status,'Due')
            self.assertIsNone(row.started_on)

    def test_supervisor_monitoring_does_not_grant_start_or_completion_of_preassigned_task(self):
        task=self.occurrence(assigned_employee='Ahmad')
        profile=self.auth('Vera')[0]
        self.assertTrue(self.access.can_view_service_task(task,profile))
        self.assertFalse(self.access.can_access_service_task(task,profile))
        with self.transaction(),self.assertRaises(ValueError):self.act('start',task,'Vera')
        with self.transaction(),self.assertRaises(ValueError):self.act('complete',task,'Vera')

    def test_both_request_apis_can_return_preassigned_work_to_a_scoped_supervisor(self):
        task=self.occurrence(assigned_employee='Ahmad')
        self.api.update(create_manual=lambda *args:task,assert_responsibility=self.access.assert_responsibility)
        for method in ('request_task','supervisor_request_task'):
            result=self.api[method]('SCHEDULE','Manual Request',operator_session_token='Vera')
            self.assertEqual(result['assigned_employee'],'Ahmad')
            self.assertEqual(result['assigned_supervisor'],'Sara')
        self.data['CFG Kanban Operator Profile']['Outsider'].kanban_role='Supervisor'
        for method in ('request_task','supervisor_request_task'):
            with self.subTest(method=method),self.assertRaises(ValueError):
                self.api[method]('SCHEDULE','Manual Request',operator_session_token='Outsider')

    def test_ad_hoc_other_supervisor_changes_followup_with_original_assignment_audited(self):
        task=self.publish(self.draft(assigned_supervisor='Sara'))
        with self.transaction():
            self.tasks.reassign(task.name,'Ahmad',['Mei'],'New shift supervisor',str(task.modified),'Vera',assigned_supervisor='Vera')
        saved=self.get_doc(self.tasks.TASK,task.name)
        self.assertEqual((saved.assigned_supervisor,saved.original_assigned_supervisor),('Vera','Sara'))
        self.assertEqual(saved.assigned_employee,'Ahmad')
        self.assertEqual(self.events[-1][1]['payload']['previous']['supervisor'],'Sara')
        self.assertEqual(self.events[-1][1]['payload']['assignment']['assigned_supervisor'],'Vera')

    def test_invalid_legacy_schedule_does_not_hide_other_due_schedule(self):
        schedule=self.schedule(assigned_supervisor=None)
        self.f.get_all=lambda *args,**kwargs:[Row(name='LEGACY',next_due_on=NOW),Row(name='VALID',next_due_on=NOW)]
        original=self.lifecycle['create_from_schedule']
        def generate(name,**kwargs):
            if name=='LEGACY':raise self.assignments.AssignmentError('Assign a Follow-up Supervisor')
            return Row(name='TASK-VALID')
        self.lifecycle['create_from_schedule']=generate
        self.assertEqual(self.lifecycle['generate_due_tasks'](),['TASK-VALID'])
        self.assertEqual(self.events[-1][0],'Standalone Task Assignment Blocked')
        self.assertEqual(self.events[-1][1]['reference_name'],'LEGACY')
        self.assertEqual(schedule.next_due_on,NOW)
        self.lifecycle['create_from_schedule']=original

    def test_floating_start_records_responsible_and_actual_employee_without_inventing_original_owner(self):
        task=self.act('start',self.occurrence(),'Ahmad')
        self.assertEqual((task.assigned_employee,task.started_by,task.assigned_supervisor),('Ahmad','Ahmad','Sara'))
        self.assertIsNone(task.original_assigned_employee)
        self.assertEqual(task.original_assigned_supervisor,'Sara')

    def test_concurrent_floating_starts_choose_only_one_responsible_employee(self):
        task=self.occurrence();barrier=threading.Barrier(2);outcomes=[]
        def start(employee):
            barrier.wait()
            try:self.act('start',task,employee);outcomes.append(('started',employee))
            except ValueError:outcomes.append(('denied',employee))
        workers=[threading.Thread(target=start,args=(employee,))for employee in ('Ahmad','Mei')]
        for worker in workers:worker.start()
        for worker in workers:worker.join(timeout=5);self.assertFalse(worker.is_alive())
        self.assertEqual([r[0]for r in outcomes].count('started'),1)
        saved=self.get_doc(self.tasks.TASK,task.name)
        self.assertEqual(saved.assigned_employee,saved.started_by);self.assertEqual(saved.assigned_supervisor,'Sara')
        self.assertEqual(sum(kind=='Standalone Task Started'for kind,_ in self.events),1)

    def test_other_supervisor_reassigns_with_reason_and_originals_survive(self):
        task=self.occurrence(assigned_employee='Ahmad')
        with self.transaction():
            self.assignments.reassign(task.name,'Ali','Vera','Shift changed',str(task.modified),'Sara')
        saved=self.get_doc(self.tasks.TASK,task.name)
        self.assertEqual((saved.assigned_employee,saved.assigned_supervisor),('Ali','Vera'))
        self.assertEqual((saved.original_assigned_employee,saved.original_assigned_supervisor),('Ahmad','Sara'))
        self.assertEqual(self.events[-1][0],'Standalone Task Reassigned')
        self.assertEqual(self.events[-1][1]['payload']['previous']['assigned_supervisor'],'Sara')
        self.assertFalse(self.access.can_access_service_task(saved,self.auth('Ahmad')[0]))
        self.assertTrue(self.access.can_access_service_task(saved,self.auth('Ali')[0]))

    def test_reassignment_refuses_operator_stale_revision_and_missing_reason(self):
        task=self.occurrence(assigned_employee='Ahmad')
        for actor,reason,revision in [('Ahmad','Move',str(task.modified)),('Sara','',str(task.modified)),('Sara','Move','stale')]:
            with self.subTest(actor=actor,reason=reason),self.transaction(),self.assertRaises((ValueError,PermissionError)):
                self.assignments.reassign(task.name,'Ali','Vera',reason,revision,actor)
        saved=self.get_doc(self.tasks.TASK,task.name)
        self.assertEqual((saved.assigned_employee,saved.assigned_supervisor),('Ahmad','Sara'))

    def test_repeated_unchanged_assignment_does_not_add_an_audit_or_reset_originals(self):
        task=self.occurrence(assigned_employee='Ahmad');before=len(self.events)
        with self.transaction():self.assignments.reassign(task.name,'Ahmad','Sara','Reviewed',str(task.modified),'Vera')
        self.assertEqual(len(self.events),before)

    def test_native_task_cannot_forge_followup_or_original_assignment(self):
        task=self.publish(self.draft())
        previous=self.get_doc(self.tasks.TASK,task.name)
        with patch.object(Doc,'get_doc_before_save',lambda doc:previous,create=True):
            for field in (*self.assignments.PROTECTED,'assigned_employee'):
                changed=self.get_doc(self.tasks.TASK,task.name);changed[field]='forged'
                with self.subTest(field=field),self.assertRaises(PermissionError):self.assignments.validate_task(changed)
