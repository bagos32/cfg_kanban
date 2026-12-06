"""Mobile supervisor scope over the actual Ad Hoc Card/draft/publication services.

Transactional/native-media doubles only; no live Task, ERPNext or S3 changes.
"""
import json
import sys
import types
from unittest.mock import patch
from cfg_kanban.tests.test_adhoc_tasks import AdHocFixture, Row


class TestMobileAdHoc(AdHocFixture):
    def setUp(self):
        super().setUp()
        self.card.adhoc_voice_enabled=1;self.card.adhoc_voice_seconds=45;self.card.adhoc_voice_max_mb=5
        self.data[self.tasks.CARD]['CARD']=self.card
        self.actor_name='Sara'
        self.mobile=types.ModuleType('cfg_kanban.services.mobile_operations')
        def company(actor,c):
            if c not in actor['companies']:raise PermissionError('Device Company denied')
        def task(actor,name,detail=False):
            value=self.get_doc(self.tasks.TASK,name);company(actor,value.company)
            if not self.tasks.access(value,actor['profile'],detail):raise PermissionError('Task scope denied')
            return value
        self.mobile._company=company;self.mobile._task=task
        self.mobile.panels=lambda actor,c:['My Tasks']if actor['profile'].mobile_enabled else[]
        self.channel=types.ModuleType('cfg_kanban.services.mobile_access')
        self.channel.can_operate=lambda p,c,panel:p.mobile_enabled and any(r.company==c and r.operate_enabled for r in p.mobile_access)
        self.patch_modules=patch.dict(sys.modules,{self.mobile.__name__:self.mobile,self.channel.__name__:self.channel});self.patch_modules.start();self.addCleanup(self.patch_modules.stop)
        import cfg_kanban.services as package
        for name,module in [('mobile_operations',self.mobile),('mobile_access',self.channel)]:
            p=patch.object(package,name,module,create=True);p.start();self.addCleanup(p.stop)
        self.adapter=self.module('mobile_adhoc')
        self.original_auth=self.tasks.require_operator
        self.tasks.require_operator=lambda _token,action=None,**kw:self.original_auth(self.actor_name,action,**kw)
        self.pictures.require_operator=lambda _token,action=None,**kw:self.original_auth(self.actor_name,action,**kw)
        for p in self.data['CFG Kanban Operator Profile'].values():p.mobile_enabled=1;p.mobile_access=[Row(company='A',operate_enabled=1)]
        self.actor=dict(profile=self.get_doc('CFG Kanban Operator Profile','Sara'),companies=['A'])

    def test_supervisor_has_card_slots_and_named_people_without_a_desk_login(self):
        self.adapter.authorize(self.actor,'adhoc_context',{'company':'A','card_name':'CARD'})
        context=self.adapter.context(self.actor,{'company':'A','card_name':'CARD'})
        self.assertEqual(context['cards'][0]['remaining'],5)
        self.assertEqual({p['employee']for p in context['people']},{'Sara','Ahmad','Mei','Ali'})
        self.assertTrue(context['cards'][0]['voice_enabled'])

    def test_preset_options_show_schedule_name_and_id_but_save_the_original_reference(self):
        self.add('CFG Kanban Task Schedule','KTS-00042',schedule_name='Loading & dispatch checklist',task_name='Check crates',
                 company='A',active=1,task_field_definitions=[],checklist='',require_supervisor_verification=0)
        self.card.adhoc_reporting_presets=[Row(task_schedule='KTS-00042')]
        self.data[self.tasks.CARD]['CARD']=self.card
        context=self.adapter.context(self.actor,{'company':'A','card_name':'CARD'})
        card=context['cards'][0]
        self.assertEqual(card['presets'],['KTS-00042'])
        self.assertEqual(card['preset_options'],[dict(value='KTS-00042',label='Loading & dispatch checklist · KTS-00042')])
        draft=self.draft(reporting_preset='KTS-00042')
        self.assertEqual(draft.adhoc_reporting_preset,'KTS-00042')
        self.assertEqual(json.loads(draft.adhoc_snapshot)['preset'],'KTS-00042')

    def test_preset_titles_do_not_expand_the_card_allowlist_or_expose_other_company_names(self):
        self.add('CFG Kanban Task Schedule','KTS-LOCAL',task_name='Local fallback name',company='A')
        self.add('CFG Kanban Task Schedule','KTS-OTHER',schedule_name='OTHER COMPANY PRIVATE NAME',company='B')
        self.add('CFG Kanban Task Schedule','KTS-NOT-ALLOWED',schedule_name='Unselected preset',company='A')
        self.card.adhoc_reporting_presets=[Row(task_schedule='KTS-LOCAL'),Row(task_schedule='KTS-OTHER')]
        self.data[self.tasks.CARD]['CARD']=self.card
        card=self.adapter.context(self.actor,{'company':'A','card_name':'CARD'})['cards'][0]
        self.assertEqual(card['preset_options'],[dict(value='KTS-LOCAL',label='Local fallback name · KTS-LOCAL'),dict(value='KTS-OTHER',label='KTS-OTHER')])
        self.assertNotIn('OTHER COMPANY PRIVATE NAME',str(card));self.assertNotIn('KTS-NOT-ALLOWED',str(card))

    def test_operator_read_only_start_flag_company_and_card_revocation_are_denied(self):
        profile=self.actor['profile']
        for change in ({'kanban_role':'Operator'},{'can_start':0},{'mobile_enabled':0}):
            original={k:profile.get(k)for k in change};profile.update(change)
            with self.assertRaises(PermissionError):self.adapter.authorize(self.actor,'adhoc_save',{'company':'A','card_name':'CARD'})
            profile.update(original)
        profile.mobile_access[0].operate_enabled=0
        with self.assertRaises(PermissionError):self.adapter.authorize(self.actor,'adhoc_context',{'company':'A'})
        profile.mobile_access[0].operate_enabled=1
        with self.assertRaises(PermissionError):self.adapter.authorize(self.actor,'adhoc_context',{'company':'B','card_name':'CARD'})
        self.data[self.tasks.CARD]['CARD'].blocked=1
        with self.assertRaises(PermissionError):self.adapter.authorize(self.actor,'adhoc_save',{'company':'A','card_name':'CARD'})

    def test_native_private_draft_reopens_and_mandatory_publication_remains_enforced(self):
        task=self.draft(brief='',safety='',prerequisites='',handover='')
        context=self.adapter.context(self.actor,{'company':'A'})
        self.assertEqual([r['name']for r in context['drafts']],[task.name])
        self.adapter.authorize(self.actor,'adhoc_draft',{'company':'A','task_name':task.name})
        draft=self.adapter.draft(self.actor,{'company':'A','task_name':task.name})
        self.assertEqual(draft['task']['assigned_employee'],'Ahmad')
        self.assertEqual(draft['task']['adhoc_helpers'][0]['employee'],'Mei')
        with self.transaction(),self.assertRaisesRegex(ValueError,'Complete before publishing'):
            self.tasks.publish(task.name,None,str(task.modified))
        self.assertEqual(self.get_doc(self.tasks.TASK,task.name).status,self.tasks.DRAFT)

    def test_instruction_uploads_require_supervisor_draft_and_never_allow_progress_substitution(self):
        task=self.draft()
        args=dict(company='A',task_name=task.name,stage='instruction')
        self.adapter.authorize(self.actor,'adhoc_photo_upload',args)
        self.adapter.instruction(self.actor,task)
        for change in ({'stage':'progress'},{'company':'B'}):
            with self.assertRaises(PermissionError):self.adapter.authorize(self.actor,'adhoc_photo_upload',dict(args,**change))
        other=dict(self.actor,profile=self.get_doc('CFG Kanban Operator Profile','Mei'))
        with self.assertRaises(PermissionError):self.adapter.instruction(other,task)
        self.publish(task)
        with self.assertRaises(PermissionError):self.adapter.authorize(self.actor,'adhoc_photo_upload',args)

    def test_publish_retry_uses_the_same_native_task_and_one_publication_event(self):
        draft=self.draft(token='MOBILE-SUPERVISOR-REQUEST-001')
        self.adapter.authorize(self.actor,'adhoc_publish',{'company':'A','task_name':draft.name})
        with self.transaction():first=self.tasks.publish(draft.name,None,str(draft.modified))
        self.adapter.authorize(self.actor,'adhoc_publish',{'company':'A','task_name':draft.name})
        with self.transaction():second=self.tasks.publish(draft.name,None,str(draft.modified))
        self.assertEqual(first['task'],second['task']);self.assertTrue(second['already_published'])
        self.assertEqual(len(self.data[self.tasks.TASK]),1)
        self.assertEqual(sum(kind=='Ad Hoc Task Published'for kind,kw in self.events),1)

    def test_native_active_limit_is_shared_with_terminal_publication(self):
        self.data[self.tasks.CARD]['CARD'].adhoc_active_limit=1
        self.publish(self.draft('Terminal assignment'))
        pending=self.draft('Mobile assignment')
        self.adapter.authorize(self.actor,'adhoc_publish',{'company':'A','task_name':pending.name})
        with self.transaction(),self.assertRaisesRegex(ValueError,'no remaining active slots'):
            self.tasks.publish(pending.name,None,str(pending.modified))
        self.assertEqual(self.get_doc(self.tasks.TASK,pending.name).status,self.tasks.DRAFT)

    def test_cached_card_and_draft_choices_do_not_survive_launch_scope_revocation(self):
        draft=self.draft();value=self.adapter.context(self.actor,{'company':'A'})
        self.data[self.tasks.CARD]['CARD'].active=0
        filtered=self.adapter.current_context(self.actor,{'company':'A'},value)
        self.assertEqual(filtered['cards'],[]);self.assertEqual(filtered['drafts'],[])
