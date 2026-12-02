"""Fleet/receipt integration model. Uses no ERP site, real Redis or physical TV."""
import datetime as dt
import json
import unittest
from unittest.mock import patch

from cfg_kanban.tests.test_network_display import Env, Row


class DisplayHealthTests(unittest.TestCase):
    def setUp(self):
        self.e=Env();self.addCleanup(self.e.close)
        self.d=self.e.approve();self.h=self.e.health;self.n=self.e.net;self.initial_writes=len(self.e.writes)
    def step(self,seconds=1):self.e.tick+=dt.timedelta(seconds=seconds)
    def meta(self):return self.h['bulk']([self.d])[self.d.name]
    def describe(self):return self.h['describe'](self.d,self.meta(),self.e.profile)
    def issue(self):return self.n['display_data']()['render_receipt']
    def ack(self,receipt):return self.n['report_display'](render_receipt=receipt,client_state='Live')['acknowledged']
    def manager(self,**kw):
        self.e.frappe.session.user='OFFICE';return self.n['manager_state'](**kw)
    def events(self):return list(self.e.data.get(self.n['EVENT'],{}).values())

    def test_contact_alone_is_not_screen_update_and_normal_polls_do_not_write_sql(self):
        before=list(self.e.writes);receipt=self.issue()
        self.assertEqual(self.describe()['connection'],'Stale')
        self.assertEqual(self.describe()['diagnostic_code'],'NO_ACK')
        self.step();self.assertTrue(self.ack(receipt))
        self.assertEqual(self.describe()['connection'],'Online')
        self.assertEqual(before,self.e.writes)
        self.assertNotIn(receipt,str(self.e.data));self.assertNotIn(receipt,str(self.e.cache.raw))

    def test_duplicate_receipt_never_extends_snapshot_or_success_time(self):
        r=self.issue();self.step();self.assertTrue(self.ack(r));original=self.meta()
        self.step(20);self.assertTrue(self.ack(r));current=self.meta()
        self.assertEqual(current['last_successful_refresh'],original['last_successful_refresh'])
        self.assertEqual(current['last_snapshot_on'],original['last_snapshot_on'])
        self.step(71);self.assertFalse(self.ack(r));self.assertEqual(self.describe()['connection'],'Stale')

    def test_wrong_device_company_or_expired_receipt_rejected(self):
        r=self.issue();other=Row(self.d);other.name='OTHER-TV'
        self.assertFalse(self.h['acknowledge'](other,self.e.profile,r))
        other.name=self.d.name;other.company='B'
        self.assertFalse(self.h['acknowledge'](other,self.e.profile,r))
        self.step(91);self.assertFalse(self.ack(r))
        self.assertFalse(self.ack('anything-not-a-real-issued-receipt'))

    def test_policy_change_and_profile_version_require_new_ack_runtime_metadata_does_not(self):
        r=self.issue();self.d.modified='worker-only';self.d.connection_status='Pending'
        self.step();self.assertTrue(self.ack(r))
        self.d.location='New area';self.assertEqual(self.describe()['diagnostic_code'],'CONFIG_CHANGED')
        r=self.issue();self.e.profile.modified='two';self.assertFalse(self.ack(r))
        self.step();self.assertTrue(self.ack(self.issue()))

    def test_late_receipt_cannot_overwrite_hidden_error_or_stale_state(self):
        for state in ('Hidden','Render Error','Stale'):
            r=self.issue();self.step();self.n['report_display'](client_state=state)
            self.step();self.assertFalse(self.ack(r));self.assertEqual(self.describe()['connection'],'Stale')
            self.step();new=self.issue();self.step();self.assertTrue(self.ack(new))
            self.assertEqual(self.describe()['connection'],'Online')

    def test_older_snapshot_ack_cannot_regress_newer_screen_or_success_time(self):
        old=self.issue();self.step(31);new=self.issue();self.step();self.assertTrue(self.ack(new));current=self.meta()
        self.step();self.assertTrue(self.ack(old))
        self.assertEqual(self.meta()['last_snapshot_on'],current['last_snapshot_on'])
        self.assertEqual(self.meta()['last_successful_refresh'],current['last_successful_refresh'])

    def test_device_auth_permission_and_scope_are_rechecked_before_acknowledgement(self):
        r=self.issue();self.e.hidden.add(('Workstation','PACK'))
        result=self.n['report_display'](render_receipt=r)
        self.assertEqual(result['state'],'Authorization Required');self.assertFalse(result['acknowledged'])
        self.assertEqual(self.describe()['diagnostic_code'],'READ_ACCESS')
        self.e.hidden.clear();self.d.state='Revoked'
        self.assertEqual(self.n['report_display'](render_receipt=r)['state'],'Revoked')
        self.assertIsNone(self.meta().get('last_successful_refresh'))

    def test_report_endpoint_rejects_foreign_origin_and_client_supplied_times(self):
        r=self.issue();self.e.local.request.headers['Origin']='https://other.local'
        with self.assertRaises(PermissionError):self.n['report_display'](render_receipt=r)
        self.e.local.request.headers['Origin']='https://test.local'
        with self.assertRaises(TypeError):self.n['report_display'](render_receipt=r,last_successful_refresh='2099')
        with self.assertRaisesRegex(ValueError,'Unsupported'):self.n['report_display'](client_state='Online')

    def test_fresh_poll_piggybacks_previous_render_and_does_not_claim_new_snapshot_rendered(self):
        r=self.issue();self.step(31)
        data=self.n['display_data'](render_receipt=r)
        self.assertTrue(data['acknowledged'])
        self.assertLess(self.e.datetime(self.meta()['last_snapshot_on']),self.e.tick)
        self.assertNotEqual(data['render_receipt'],r)

    def test_fresh_contact_but_stale_ack_or_queued_render_is_stale(self):
        r=self.issue();self.step();self.ack(r);self.step(91);self.issue()
        self.assertEqual(self.describe()['connection'],'Stale')
        self.assertEqual(self.describe()['diagnostic_code'],'STALE_DATA')

    def test_offline_and_long_profile_interval_thresholds(self):
        self.issue();self.step(91);self.assertEqual(self.describe()['connection'],'Offline')
        self.e.profile.refresh_interval_seconds=120
        self.issue();self.step(100);self.assertEqual(self.describe()['connection'],'Stale')
        self.step(261);self.assertEqual(self.describe()['connection'],'Offline')

    def test_pending_disabled_revoked_expired_site_disabled_and_profile_scope(self):
        self.assertEqual(self.describe()['connection'],'Pending')
        self.step(301);self.assertEqual(self.describe()['connection'],'Offline')
        for saved,expected in [('Disabled','Disabled'),('Revoked','Revoked'),('Awaiting Pairing','Pending')]:
            self.d.state=saved;self.assertEqual(self.describe()['connection'],expected)
        self.d.state='Active';self.d.credential_expiry=self.e.tick-dt.timedelta(seconds=1)
        self.assertEqual(self.describe()['connection'],'Expired')
        self.d.credential_expiry=self.e.tick+dt.timedelta(days=5)
        self.assertTrue(self.describe()['expiry_warning'])
        self.e.frappe.conf['cfg_network_display_enabled']=0;self.assertEqual(self.describe()['connection'],'Disabled')
        self.e.frappe.conf['cfg_network_display_enabled']=1;self.e.profile.active=0
        self.assertEqual(self.describe()['connection'],'Authorization Required')

    def test_ip_is_ephemeral_and_not_saved_by_monitor(self):
        r=self.issue();self.step();self.ack(r)
        self.assertEqual(self.meta()['ip'],'10.0.0.10')
        self.h['monitor_displays']();self.assertNotIn('10.0.0.10',str(self.e.data))
        self.step(601);self.assertIsNone(self.meta()['ip'])

    def test_worker_persists_state_transitions_and_five_minute_summaries_without_poll_writes(self):
        self.h['monitor_displays']();self.assertEqual(self.d.connection_status,'Pending')
        first=len(self.e.writes);self.h['monitor_displays']();self.assertEqual(first,len(self.e.writes))
        r=self.issue();self.step();self.ack(r);self.h['monitor_displays']()
        self.assertEqual(self.d.connection_status,'Online');self.assertTrue(self.d.last_successful_refresh)
        before=len(self.e.writes);self.h['monitor_displays']();self.assertEqual(before,len(self.e.writes))
        self.step(91);self.h['monitor_displays']();self.assertEqual(self.d.connection_status,'Offline')
        self.step(300);before=len(self.e.writes);self.h['monitor_displays']()
        self.assertEqual(len(self.e.writes),before+1) # Summary, no duplicate transition.
        transitions=[r for r in self.events() if r.event_type=='Connection State Observed']
        self.assertEqual([json.loads(r.details)['to_state'] for r in transitions],['Pending','Online','Offline'])
        self.assertTrue(all(doctype in (self.n['DEVICE'],self.n['EVENT']) for doctype,_ in self.e.writes[self.initial_writes:]))

    def test_errors_are_static_and_coalesced_and_config_race_skips_worker_save(self):
        self.issue();self.h['problem'](self.d,'unexpected raw exception')
        self.assertEqual(self.describe()['diagnostic_code'],'DATA_UNAVAILABLE')
        self.h['monitor_displays']();before=len([r for r in self.events() if r.event_type=='Display Diagnostic'])
        self.step(60);self.h['problem'](self.d,'DATA_UNAVAILABLE');self.h['monitor_displays']()
        self.assertEqual(before,len([r for r in self.events() if r.event_type=='Display Diagnostic']))
        self.step(301);self.h['problem'](self.d,'DATA_UNAVAILABLE');self.h['monitor_displays']()
        self.assertEqual(before+1,len([r for r in self.events() if r.event_type=='Display Diagnostic']))
        self.step(301);before=list(self.e.writes)
        original=self.n['_lock']
        def altered(*args):self.d.location='Changed while locked';return original(*args)
        import sys
        with patch.object(sys.modules['cfg_kanban.services.network_display'],'_lock',altered):self.h['monitor_displays']()
        self.assertEqual(before,self.e.writes)

    def test_manager_scoped_status_summary_filters_pagination_and_selected_visibility(self):
        self.issue();self.d.credential_expiry=self.e.tick+dt.timedelta(days=2)
        extra=self.e.add(self.n['DEVICE'],'OTHER-TV',**{k:v for k,v in self.d.items() if k not in ('doctype','name')})
        extra.company='B'
        result=self.manager(status='Stale',page_length=1)
        self.assertEqual(result['summary']['registered'],1);self.assertEqual(result['summary']['Stale'],1)
        self.assertEqual(result['summary']['expiring_soon'],1)
        self.assertEqual(result['devices'][0]['name'],self.d.name)
        result=self.manager(status='Online');self.assertEqual(result['devices'],[])
        self.assertEqual(result['summary']['Stale'],1) # Summary independent of status filter.
        result=self.manager(location='not here',selected_device=self.d.name)
        self.assertEqual(result['devices'],[]);self.assertTrue(result['selected_accessible'])
        self.e.hidden.add((self.n['DEVICE'],self.d.name));self.assertFalse(self.manager(selected_device=self.d.name)['selected_accessible'])
        with self.assertRaises(PermissionError):self.manager(company='B')
        with self.assertRaises(ValueError):self.manager(status='anything')

    def test_fleet_limit_pagination_pending_count_and_no_credential_disclosure(self):
        self.e.frappe.get_roles=lambda user=None:['System Manager']
        for i in range(6):self.e.add(self.n['DEVICE'],'TV-'+str(i),**{k:v for k,v in self.d.items() if k not in ('doctype','name')})
        result=self.manager(page_length=2,start=2)
        self.assertEqual(result['total_matching'],7);self.assertTrue(result['has_more']);self.assertEqual(len(result['devices']),2)
        self.assertEqual(result['pending_unassigned'],0)
        import sys
        with patch.object(sys.modules['cfg_kanban.services.display_health'],'MAX_DEVICES',3):
            result=self.manager()
        self.assertTrue(result['limited']);self.assertEqual(result['summary']['registered'],3)
        self.assertNotIn('token_hash',str(result));self.assertNotIn('pairing_code',str(result))

    def test_history_keeps_company_and_record_scope_sanitizes_and_paginates(self):
        self.e.frappe.session.user='OFFICE'
        self.n['_event'](self.d,'Display Diagnostic',diagnostic_code='RENDER_FAILED',raw='private stack')
        self.n['_event'](self.d,'Authorization Rejected',outcome='Read Scope Rejected')
        history=self.n['display_history'](self.d.name)
        diagnostic=[r for r in history['events'] if r['event_type']=='Display Diagnostic'][0]
        self.assertTrue(any(r['details'].get('outcome')=='Read Scope Rejected' for r in history['events']))
        self.assertNotIn('raw',diagnostic['details']);self.assertIn('rendering',diagnostic['diagnostic'])
        for _ in range(30):self.n['_event'](self.d,'Connection State Observed',to_state='Stale')
        history=self.n['display_history'](self.d.name);self.assertEqual(len(history['events']),25);self.assertTrue(history['has_more'])
        self.assertLess(len(self.n['display_history'](self.d.name,start=25)['events']),25)
        self.e.hidden.add((self.n['DEVICE'],self.d.name))
        with self.assertRaises(PermissionError):self.n['display_history'](self.d.name)
        self.e.frappe.session.user='Guest'
        with self.assertRaises(PermissionError):self.n['manager_state']()


if __name__=='__main__':unittest.main()
