"""Country/timezone setup and named Company connections. No live Google/ERP access."""
import copy
import datetime as dt
import json
from pathlib import Path
import types
import unittest
from unittest.mock import patch

from cfg_kanban.integrations import google_route_optimizer as google
from cfg_kanban.integrations import google_route_profiles as profiles
from cfg_kanban.services import route_planner_model as model
from cfg_kanban.tests.test_route_planner_model import snapshot
from cfg_kanban.tests.test_route_sheets import Doc
from cfg_kanban.tests.test_vehicle_overview import Row


class TestPlanningCountries(unittest.TestCase):
    def setUp(self):
        self.rows={('Company','A'):Doc(name='A',country='Malaysia'),('Country','Malaysia'):Doc(name='Malaysia'),
            ('Country','Germany'):Doc(name='Germany'),('Country','United States'):Doc(name='United States')}
        self.reads=[]
        self.doc=Doc(name='SETUP',company='A')
    def read(self,doctype,name):
        self.reads.append((doctype,name));result=self.rows[(doctype,name)];result.check_permission('read');return result
    def test_legacy_settings_keep_malaysia_timezone_and_need_no_google_setup(self):
        profiles.validate_settings(self.doc,self.read)
        self.assertEqual(self.doc.operating_country,'Malaysia')
        self.assertEqual(self.doc.planning_timezone,'Asia/Kuala_Lumpur')
        self.assertEqual(self.doc.google_agreement_type,'Not Reviewed')
        self.assertFalse(self.doc.google_connection_profile)
    def test_new_foreign_company_requires_explicit_timezone(self):
        self.rows[('Company','A')].country='Germany';self.doc.name=None
        with self.assertRaisesRegex(ValueError,'explicitly'):profiles.validate_settings(self.doc,self.read)
        self.doc.planning_timezone='Europe/Berlin';profiles.validate_settings(self.doc,self.read)
        self.assertEqual(self.doc.operating_country,'Germany')
    def test_existing_explicit_timezone_cannot_be_cleared_into_legacy_default(self):
        self.doc.update(_before=Doc(company='A',planning_timezone='Europe/Berlin'),planning_timezone=None)
        with self.assertRaisesRegex(ValueError,'cannot be cleared'):profiles.validate_settings(self.doc,self.read)

    def test_operating_country_and_google_billing_country_are_independent(self):
        self.doc.update(operating_country='Germany',planning_timezone='Europe/Berlin',
            google_billing_country='Malaysia',google_agreement_type='Standard non-EEA')
        profiles.validate_settings(self.doc,self.read)
        self.assertEqual(self.doc.google_billing_country,'Malaysia')
        self.assertEqual(self.doc.google_agreement_type,'Standard non-EEA')
    def test_unknown_timezone_country_permission_alias_agreement_and_url_are_rejected(self):
        cases=[dict(planning_timezone='Not/A_Zone'),dict(google_connection_profile='../unsafe'),
            dict(google_agreement_type='Approved'),dict(google_agreement_type='Standard EEA'),
            dict(google_terms_url='http://public.example/terms'),dict(google_privacy_url='https://user:password@example.com/'),
            dict(google_privacy_url='https://example.com/path#secret'),dict(google_terms_url=True),
            dict(google_review_reference='x'*2001)]
        for values in cases:
            with self.subTest(values=values),self.assertRaises(ValueError):profiles.validate_settings(Doc(name='S',company='A',**values),self.read)
        self.rows[('Country','Germany')]._denied=True
        with self.assertRaises(PermissionError):profiles.validate_settings(Doc(name='S',company='A',operating_country='Germany'),self.read)
    def test_notice_urls_match_schema_and_frappe_v15_length_boundaries(self):
        root=Path(__file__).resolve().parents[1]
        schema=json.loads((root/'cfg_kanban/doctype/cfg_kanban_route_planner_settings/cfg_kanban_route_planner_settings.json').read_text())
        fields={row['fieldname']:row for row in schema['fields']}
        prefix='https://example.com/'
        for name in ('google_terms_url','google_privacy_url'):
            self.assertEqual(fields[name]['length'],profiles.NOTICE_URL_MAX_LENGTH)
            self.assertEqual(fields[name]['length'],1000)
            for length in (1000,1001,2000):
                doc=Doc(name='S',company='A',**{name:prefix+'a'*(length-len(prefix))})
                if length==1000:
                    profiles.validate_settings(doc,self.read)
                    self.assertEqual(len(doc[name]),1000)
                else:
                    with self.assertRaisesRegex(ValueError,'1000 characters or fewer'):
                        profiles.validate_settings(doc,self.read)
        # The separate Small Text review reference is not a varchar URL.
        doc=Doc(name='S',company='A',google_review_reference='x'*2000)
        profiles.validate_settings(doc,self.read)

    def test_each_company_has_its_own_local_clock(self):
        for timezone,offset in [('Asia/Kuala_Lumpur','+08:00'),('Asia/Kolkata','+05:30'),
                ('Europe/Berlin','+01:00'),('America/New_York','-05:00'),('Pacific/Auckland','+13:00')]:
            source=snapshot();source['settings']['planning_timezone']=timezone
            result=model.readiness(source);self.assertTrue(result['ready'],result['errors'])
            self.assertEqual(result['planning_timezone'],timezone)
            self.assertEqual(result['model']['start_time'],'2026-11-22T08:00:00'+offset)
            reply=model.mock_solve(result['model'])
            self.assertEqual(model.validate_proposal(result['model'],reply),['S0002','S0001'])
            request=google.build_request(result['model'])
            self.assertEqual(request['model']['globalStartTime'],'2026-11-22T08:00:00'+offset)
    def test_daylight_saving_uses_trip_date_not_a_country_fixed_offset(self):
        source=snapshot();source['settings']['planning_timezone']='Europe/Berlin'
        source['trip']['trip_date']='2026-07-01'
        self.assertTrue(model.readiness(source)['model']['start_time'].endswith('+02:00'))
        source['trip']['trip_date']='2026-11-22'
        self.assertTrue(model.readiness(source)['model']['start_time'].endswith('+01:00'))
    def test_ambiguous_and_nonexistent_local_times_block_instead_of_guessing(self):
        for date,text in [(dt.date(2026,3,29),'02:30'),(dt.date(2026,10,25),'02:30')]:
            with self.subTest(date=date),self.assertRaisesRegex(ValueError,'daylight-saving'):
                model.clock(text,date,'Europe/Berlin')
        source=snapshot();source['settings'].update(planning_timezone='Europe/Berlin',shift_start='02:30')
        source['trip']['trip_date']='2026-03-29'
        self.assertFalse(model.readiness(source)['ready'])
    def test_utc_response_times_compare_by_instant_in_the_local_company_day(self):
        source=snapshot();source['settings']['planning_timezone']='America/New_York'
        payload=model.readiness(source)['model'];reply=model.mock_solve(payload)
        for visit in reply['visits']:
            visit['start_time']=model.timestamp(visit['start_time']).astimezone(dt.timezone.utc).isoformat()
        reply['end_time']=model.timestamp(reply['end_time']).astimezone(dt.timezone.utc).isoformat()
        self.assertEqual(model.validate_proposal(payload,reply),['S0002','S0001'])


class TestCompanyGoogleConnections(unittest.TestCase):
    def setUp(self):
        from cfg_kanban.tests.test_google_route_connection import TestGoogleRouteConnection
        self.case=TestGoogleRouteConnection();self.case.setUp();self.addCleanup(self.case.doCleanups)
        c=self.case
        self.rows={('Company','A'):Row(name='A'),('Company','B'):Row(name='B')}
        for company,timezone,country in [('A','Asia/Kuala_Lumpur','Malaysia'),('B','Europe/Berlin','Germany')]:
            self.rows[('CFG Kanban Route Planner Settings',company)]=Row(name=company,company=company,
                modified='2026-11-29 17:00:00',operating_country=country,planning_timezone=timezone,
                google_connection_profile='shared',google_billing_country='Malaysia',google_agreement_type='Standard non-EEA')
        def read(doctype,name):
            value=self.rows[(doctype,name)];value.check_permission('read');return value
        self.office=Row(_read=read,_company=lambda name:read('Company',name))
        c.ns['_office']=lambda:self.office
        c.frappe.get_list=lambda doctype,filters,**kw:[filters['company']] if (doctype,filters['company']) in self.rows else []
        c.frappe.get_all=c.frappe.get_list
        c.frappe.conf['cfg_google_route_company_profiles']={'shared':dict(enabled=1,companies=['A','B'],
            project_id='cfg-route-test',credentials_file=str(c.path),billing_country='Malaysia',agreement_type='Standard non-EEA')}
        self.id='dev-company-check-20261129'
    def setting(self,company):return self.rows[('CFG Kanban Route Planner Settings',company)]
    def enqueue(self,company):return self.case.ns['enqueue_check'](self.id,company=company)
    def job(self,company):return self.case.jobs[(self.case.frappe.local.site,self.case.ns['_job_id'](self.id,company))]
    def read(self,company):return self.case.ns['get_check'](self.id,company=company)
    def worker(self,company):
        c=self.case;job=self.job(company);c.active=job;job.state='started';c.frappe.local.job=Row(method=c.ns['METHOD'])
        job.result=c.ns['_run_check'](**job.kwargs['kwargs']);job.state='finished';c.active=None;return job.result
    def test_shared_profile_has_separate_company_job_id_scope_and_timezone(self):
        for company in ('A','B'):
            self.assertEqual(self.enqueue(company)['state'],'Queued')
            result=self.worker(company);self.assertEqual(result['state'],'Passed',result)
            self.assertEqual(result['company'],company);self.assertFalse(self.read(company)['live_trip_acceptance'])
            clock=self.case.client.validate.call_args.args[1]['start_time']
            zone=model.planning_zone(self.setting(company).planning_timezone)
            expected=model.clock('08:00',dt.datetime.now(zone).date(),zone.key)
            self.assertEqual(model.timestamp(clock).utcoffset(),expected.utcoffset())
        self.assertNotEqual(self.job('A').id,self.job('B').id)
        self.assertEqual(len(self.case.enqueued),2)
        self.assertEqual(self.case.ns['get_check'](self.id)['state'],'Not Found')
    def test_independent_google_projects_use_only_the_selected_credentials(self):
        info=json.loads(self.case.path.read_text())
        info['service_account_impersonation_url']=info['service_account_impersonation_url'].replace('cfg-route-test.iam','cfg-route-second.iam')
        path=Path(self.case.temp.name)/'second.json';path.write_text(json.dumps(info));path.chmod(0o600)
        self.case.frappe.conf['cfg_google_route_company_profiles']['separate']=dict(enabled=1,companies=['B'],
            project_id='cfg-route-second',credentials_file=str(path),billing_country='Germany',agreement_type='Standard EEA')
        self.setting('B').update(google_connection_profile='separate',google_billing_country='Germany',google_agreement_type='Standard EEA')
        self.enqueue('B');result=self.worker('B');self.assertEqual(result['state'],'Passed')
        self.assertEqual(result['project_id'],'cfg-route-second');self.assertIn('@cfg-route-second.iam',result['service_account'])
        sent=self.case.client.validate.call_args.args[0]
        self.assertEqual(sent['credentials_file'],str(path));self.assertNotIn('credentials_file',json.dumps(result))
    def test_wrong_company_alias_is_denied_before_any_credential_read_or_network(self):
        self.case.frappe.conf['cfg_google_route_company_profiles']['shared']['companies']=['A']
        with patch.object(self.case.runtime,'read_configuration',wraps=self.case.runtime.read_configuration) as read:
            with self.assertRaisesRegex(ValueError,'allowlist'):self.enqueue('B')
        read.assert_not_called();self.case.client.validate.assert_not_called();self.assertEqual(self.case.enqueued,[])
    def test_company_and_settings_permissions_are_rechecked_for_queue_and_readback(self):
        self.rows[('Company','B')]._denied=True
        with self.assertRaises(PermissionError):self.enqueue('B')
        with self.assertRaises(PermissionError):self.read('B')
        self.rows[('Company','B')]._denied=False
        self.rows[('CFG Kanban Route Planner Settings','B')]._denied=True
        with self.assertRaises(PermissionError):self.enqueue('B')
        self.case.client.validate.assert_not_called()
    def test_settings_read_revocation_also_blocks_retained_company_result(self):
        self.enqueue('A');self.worker('A')
        self.setting('A')._denied=True
        with self.assertRaises(PermissionError):self.read('A')

    def test_worker_stops_after_company_access_revocation_or_profile_removal(self):
        self.enqueue('A');self.rows[('Company','A')]._denied=True
        self.assertEqual(self.worker('A')['code'],'AUTHORITY');self.case.client.validate.assert_not_called()
        self.rows[('Company','A')]._denied=False
        self.case.frappe.conf['cfg_google_route_company_profiles']['shared']['companies']=['B']
        self.assertEqual(self.worker('A')['code'],'COMPANY_PROFILE');self.case.client.validate.assert_not_called()
    def test_worker_fences_changed_company_setup_and_project_before_network(self):
        self.enqueue('A');self.setting('A').modified='2026-11-29 17:01:00'
        self.assertEqual(self.worker('A')['code'],'CONFIGURATION_CHANGED');self.case.client.validate.assert_not_called()
    def test_wrong_billing_country_agreement_or_disabled_profile_cannot_use_default_site_credentials(self):
        mutations=[lambda p:p.update(billing_country='Germany'),lambda p:p.update(agreement_type='Standard EEA'),
            lambda p:p.update(enabled=0),lambda p:p.update(companies='A'),lambda p:p.update(private_key='SENSITIVE')]
        original=copy.deepcopy(self.case.frappe.conf['cfg_google_route_company_profiles']['shared'])
        for mutate in mutations:
            profile=copy.deepcopy(original);mutate(profile);self.case.frappe.conf['cfg_google_route_company_profiles']['shared']=profile
            with self.assertRaises(ValueError):self.enqueue('A')
        self.case.client.validate.assert_not_called();self.assertEqual(self.case.enqueued,[])
    def test_missing_company_profile_never_falls_back_to_site_connection(self):
        self.setting('A').google_connection_profile=None
        with patch.object(self.case.runtime,'read_configuration') as read:
            with self.assertRaisesRegex(ValueError,'Company'):self.enqueue('A')
        read.assert_not_called();self.case.client.validate.assert_not_called()
    def test_changed_project_and_credentials_while_queued_stop_old_request(self):
        self.enqueue('A')
        info=json.loads(self.case.path.read_text())
        info['service_account_impersonation_url']=info['service_account_impersonation_url'].replace('cfg-route-test.iam','cfg-route-second.iam')
        path=Path(self.case.temp.name)/'changed.json';path.write_text(json.dumps(info));path.chmod(0o600)
        self.case.frappe.conf['cfg_google_route_company_profiles']['shared'].update(project_id='cfg-route-second',credentials_file=str(path))
        self.assertEqual(self.worker('A')['code'],'CONFIGURATION_CHANGED');self.case.client.validate.assert_not_called()
    def test_company_runtime_inspection_has_scope_but_cannot_enqueue_or_call_api(self):
        result=self.case.ns['inspect_runtime'](company='B')
        self.assertEqual(result['company'],'B');self.assertEqual(result['planning_timezone'],'Europe/Berlin')
        self.assertEqual(result['mode'],'INSPECT_ONLY');self.assertFalse(result['live_trip_acceptance'])
        self.assertEqual(self.case.enqueued,[]);self.case.client.validate.assert_not_called()

    def test_duplicate_company_checks_replay_without_repeat_network(self):
        self.enqueue('A');first=self.worker('A');self.assertEqual(self.enqueue('A')['state'],'Passed')
        self.assertEqual(self.read('A')['checked_on'],first['checked_on'])
        self.assertEqual(len(self.case.enqueued),1);self.case.client.validate.assert_called_once()
    def test_forged_company_job_or_result_is_rejected(self):
        self.enqueue('A');job=self.job('A');job.kwargs['kwargs']['company']='B'
        with self.assertRaises(PermissionError):self.read('A')
        job.kwargs['kwargs']['company']='A';self.worker('A');job.result['company']='B'
        self.assertEqual(self.read('A')['code'],'RESULT')
    def test_profile_choices_reveal_only_allowed_aliases_not_paths_or_other_companies(self):
        conf=copy.deepcopy(self.case.frappe.conf)
        conf['cfg_google_route_company_profiles']['foreign']=dict(enabled=1,companies=['B'],credentials_file='SENSITIVE')
        self.assertEqual(profiles.profile_choices(conf,'A'),['shared'])
        self.assertNotIn('SENSITIVE',json.dumps(profiles.profile_choices(conf,'A')))
    def test_country_or_agreement_selection_never_changes_mock_provider_or_live_acceptance(self):
        self.setting('A').google_agreement_type='Negotiated / Reseller'
        self.case.frappe.conf['cfg_google_route_company_profiles']['shared']['agreement_type']='Negotiated / Reseller'
        self.enqueue('A');result=self.worker('A');self.assertEqual(result['state'],'Passed')
        self.assertFalse(self.read('A')['live_trip_acceptance']);self.assertEqual(model.PROVIDER,'Mock (test only)')

class TestCompanyPlannerIntegration(unittest.TestCase):
    def setUp(self):
        from cfg_kanban.tests.test_route_planner import TestRoutePlanner
        self.case=TestRoutePlanner();self.case.setUp();self.addCleanup(self.case.doCleanups)
        self.case.b.add('Country','Germany',code='de')
        self.case.b.add('Country','Malaysia',code='my')
        self.case.data['Company']['A'].country='Germany'
        self.case.frappe.conf={'cfg_google_route_company_profiles':{
            'allowed':dict(enabled=1,companies=['A'],credentials_file='SENSITIVE'),
            'foreign':dict(enabled=1,companies=['B'])}}
    def test_native_setup_options_are_company_scoped_and_reveal_no_configuration_secrets(self):
        result=self.case.ns['get_setup_options']('A')
        self.assertEqual(result['operating_country'],'Germany')
        self.assertIn('Europe/Berlin',result['timezones']);self.assertEqual(result['google_profiles'],['allowed'])
        self.assertFalse(result['live_trip_acceptance']);self.assertNotIn('SENSITIVE',json.dumps(result))
        self.case.data['Company']['B']._denied=True
        with self.assertRaises(PermissionError):self.case.ns['get_setup_options']('B')
    def test_setup_options_keep_existing_settings_record_permissions(self):
        self.case.data[self.case.ns['SETTINGS']]['SETTINGS']._denied=True
        with self.assertRaises(PermissionError):self.case.ns['get_setup_options']('A')

    def test_company_planning_timezone_is_captured_in_run_and_preserved_in_history(self):
        c=self.case;c.settings.update(operating_country='Germany',planning_timezone='Europe/Berlin')
        run=c.ready();view=c.ns['_view'](c.get_doc(c.ns['RUN'],run.name))
        self.assertEqual(view['planning_timezone'],'Europe/Berlin')
        self.assertTrue(view['proposed'][0]['start_time'].endswith('+01:00'))
        c.settings.planning_timezone='America/New_York'
        self.assertEqual(c.ns['_view'](c.get_doc(c.ns['RUN'],run.name))['planning_timezone'],'Europe/Berlin')
    def test_changed_timezone_makes_prior_proposal_stale_and_blocks_acceptance(self):
        c=self.case;run=c.ready();original=copy.deepcopy(c.data['CFG Kanban Delivery Trip']['TRIP1'])
        c.settings.planning_timezone='Europe/Berlin'
        with self.assertRaisesRegex(ValueError,'changed'):c.decide(run)
        self.assertEqual(c.data['CFG Kanban Delivery Trip']['TRIP1'],original)
    def test_normal_settings_validation_accepts_other_country_without_changing_mock_provider(self):
        c=self.case;doc=c.get_doc(c.ns['SETTINGS'],'SETTINGS')
        doc.update(operating_country='Germany',planning_timezone='Europe/Berlin')
        c.ns['validate_settings'](doc)
        self.assertEqual(doc.planning_timezone,'Europe/Berlin');self.assertEqual(doc.provider,model.PROVIDER)


if __name__=='__main__':unittest.main()
