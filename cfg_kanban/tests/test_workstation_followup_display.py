"""Floor + TV integration of the read-only output projection, including warm caches."""
import unittest

from test_network_display import Env, Row
import test_workstation_followups as facts_module


class OutputDisplayTests(unittest.TestCase):
    def setUp(self):
        self.e = Env()
        facts = facts_module.FollowupTests()
        facts.setUp()
        for doctype, rows in facts.data.items():
            self.e.data.setdefault(doctype, {}).update(rows)
        self.e.frappe.get_meta = facts.frappe.get_meta
        for job in self.e.data['Job Card'].values():
            job.company = 'A'
        self.e.dash._profile_dashboard.__globals__['overlay_dispatch'] = lambda rows: rows
        self.e.add('Workstation', 'WASH')
        self.e.profile.workstations = [Row(workstation='WASH', enabled=1, display_order=1, idx=1)]
        self.e.profile.show_output_followups = 1
        self.device = Row(company='A', authorized_by='OFFICE')

    def tearDown(self):
        self.e.close()

    def tv(self):
        return self.e.prod['snapshot'](self.device, self.e.profile)

    def test_floor_and_tv_keep_followups_without_active_executions_or_show_completed(self):
        native = self.e.dash._profile_dashboard(self.e.profile)
        tv = self.tv()
        self.assertEqual(native['stations'][0]['state'], 'Follow-up pending')
        self.assertEqual([r['qty'] for r in native['stations'][0]['followups']], [25, 75])
        self.assertEqual([r['qty'] for r in tv['stations'][0]['rows']], [25, 75])
        self.assertEqual((native['statistics']['good_qty'], tv['statistics']['good_qty']), (0, 0))
        self.assertEqual(tv['stations'][0]['total_queued'], 0)
        self.assertEqual(tv['stations'][0]['total_followups'], 2)
        self.assertFalse(self.e.writes)

    def test_low_queue_depth_does_not_truncate_output_work(self):
        self.e.profile.queue_depth = 1
        self.assertEqual(len(self.tv()['stations'][0]['rows']), 2)

    def test_warm_cache_rejects_revoked_declaration_or_parent_read(self):
        for doctype, name in [('CFG Kanban Output Declaration', 'OUT'), ('Work Order', 'WO'), ('CFG Kanban Cycle', 'OWNER')]:
            self.e.hidden.clear()
            self.tv()
            self.e.hidden.add((doctype, name))
            with self.assertRaises(PermissionError):
                self.tv()
        self.e.hidden.clear()

    def test_warm_cache_rechecks_fields_and_all_reads_keep_authorizing_user(self):
        self.e.frappe.session.user = 'Guest'
        self.tv()
        self.assertTrue(all(user == 'OFFICE' for _doctype, user, _fields in self.e.queries))
        self.assertEqual(self.e.frappe.session.user, 'Guest')
        self.e.denied_fields.add(('CFG Kanban Output Declaration', 'qty'))
        with self.assertRaises(PermissionError):
            self.tv()

    def test_public_projection_excludes_operator_evidence_and_dispatch_authority(self):
        for row in self.tv()['stations'][0]['rows']:
            self.assertNotIn('operator', row)
            self.assertNotIn('operator_session', row)
            self.assertNotIn('dispatch_queue', row)
            self.assertNotIn('source_snapshot', row)


if __name__ == '__main__':
    unittest.main()
