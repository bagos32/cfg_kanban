"""Real adapter/transition with in-memory Frappe. Live DB and device checks separate."""
import ast
import datetime as dt
import hmac
import json
import sys
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from cfg_kanban.services import permission_bridge_model as model

ROOT = Path(__file__).resolve().parents[1]
PLAN = 'CFG Kanban Dispatch Plan'
BRIDGE = 'CFG Kanban Permission Bridge'


class Row(dict):
    def __getattr__(self, name):
        if name.startswith('__'):
            raise AttributeError(name)
        return self.get(name)

    def __setattr__(self, name, value):
        self[name] = value

    def db_set(self, values, **kwargs):
        self.update(values)


def functions(path, context):
    nodes = []
    for node in ast.parse((ROOT / path).read_text()).body:
        if isinstance(node, (ast.FunctionDef, ast.Assign)):
            if isinstance(node, ast.FunctionDef):
                node.decorator_list = []
            nodes.append(node)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), context)
    return Row(context)


class TestDispatchApprovals(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.touches = []
        self.sql = []
        self.native = False
        self.native_link_denied = False
        self.native_company_denied = False
        self.native_checks = []
        self.allowed_companies = []
        self.executor_denied = set()
        self.data = {}
        self.lock = None
        self.session = Row(name='KOS-SUP', terminal_user='terminal@example.com', employee='SUP',
                           operator_profile='SUP', active=1, development_proxy=0)
        self.operator = Row(name='SUP', employee='SUP', kanban_role='Supervisor', can_override=1,
                            view_all_responsibilities=0, responsibilities=[Row(responsibility='Logistics Dispatch')],
                            erp_bridge_roles=[Row(erp_role='Dispatch Supervisor', company='Company A',
                                                   responsibility='Logistics Dispatch')])
        self.setup = Row(name='Company A', company='Company A', enabled=1,
                         allow_dispatch_approvals=1, execution_user='private@example.com')
        self.data[BRIDGE] = {'Company A': self.setup}
        self.data['Employee'] = {'SUP': Row(name='SUP', status='Active', employee_name='Sara')}
        self.data['Company'] = {name: Row(doctype='Company', name=name, owner='Administrator')
                                for name in ('Company A', 'Company B')}
        self.data['Role'] = {'Dispatch Supervisor': Row(disabled=0), 'Expired Role': Row(disabled=0)}
        self.data['User'] = {'private@example.com': Row(name='private@example.com', enabled=1, user_type='System User')}
        self.plan = Row(doctype=PLAN, name='DPL-1', owner='office@example.com', state='Awaiting Approval',
                        company='Company A', dispatch_responsibility='Logistics Dispatch', priority='Normal',
                        submitted_on=dt.datetime(2026, 12, 11, 9), created_on=dt.datetime(2026, 12, 11, 8),
                        customer='Customer A', source_warehouse='Source A', destination_warehouse='Lorry A',
                        office_delivery_trip='KTRIP-1', profile_snapshot_hash='POLICY-A',
                        private_secret='NEVER DISPLAY', lines=[Row(name='LINE1', item_code='ITEM-A',
                         item_name='Product A', requested_qty=24, stock_uom='Nos', batch_no='B1')])
        self.data[PLAN] = {self.plan.name: self.plan}
        permissions = [Row(role='Dispatch Supervisor', read=1), Row(role='Stock Manager', read=1)]
        self.fields = {name: Row(fieldname=name, permlevel=0) for name in (
            'state', 'company', 'business_label', 'dispatch_profile', 'dispatch_responsibility',
            'dispatch_point', 'tag_policy', 'stock_rotation_policy', 'destination_assignment_policy',
            'source_warehouse', 'destination_warehouse', 'plan_type', 'fulfilment_mode', 'customer',
            'customer_site', 'sales_order', 'required_date', 'trip_date', 'priority', 'office_delivery_trip',
            'vehicle_reference', 'submitted_by_operator', 'submitted_on', 'created_on', 'approved_by_operator',
            'approved_on', 'lines', 'item_code', 'item_name', 'batch_no', 'stock_uom', 'requested_qty',
            'cancelled_before_loading')}
        self.meta = {name: Row(permissions=permissions, get_field=lambda field: self.fields.get(field))
                     for name in (PLAN, 'Company', 'CFG Kanban Dispatch Plan Line')}
        self.f = Row(PermissionError=PermissionError, _dict=Row,
                     get_doc=lambda doctype, name, **kw: self.data[doctype][name],
                     get_meta=lambda doctype: self.meta[doctype], has_permission=self.has_permission,
                     get_roles=lambda user=None: ['Stock Manager', 'All', 'Desk User'] if self.native else ['Kanban Terminal', 'All', 'Desk User'],
                     get_all=self.query, get_list=self.query, throw=self.throw)
        self.f.permissions = Row(get_user_permissions=lambda user: {'Company': self.allowed_companies},
            get_allowed_docs_for_doctype=lambda values, doctype: [r['doc'] for r in values
                if not r.get('applicable_for') or r['applicable_for'] == doctype])
        self.f.permissions.has_permission = self.quiet_native_permission
        self.f.local = Row(request=object())
        self.f.session = Row(user=self.session.terminal_user)
        self.f.db = Row(get_value=self.get_value, sql=self.lock_plan)
        self.planning = functions('services/dispatch_planning.py', dict(frappe=self.f, cint=lambda x: int(x or 0),
            record=lambda kind, **values: self.events.append((kind, values)), now_datetime=lambda: dt.datetime(2026, 12, 11, 12)))
        self.ns = functions('services/dispatch_approvals.py', dict(frappe=self.f, planning=self.planning,
            roles=model, hmac=hmac, cint=lambda x: int(x or 0), getdate=lambda: dt.date(2026, 12, 11),
            require_operator=self.require_operator))

    def throw(self, message, error=ValueError):
        raise error(message)

    def require_operator(self, token, touch_activity=True):
        self.touches.append(touch_activity)
        if token != 'TOKEN' or not self.session.active:
            raise PermissionError('Invalid operator session')
        return self.operator, self.session

    def has_permission(self, doctype, ptype, doc=None, user=None):
        if user == 'private@example.com':
            return doctype not in self.executor_denied
        if doctype == PLAN and self.native_link_denied:
            return False
        if doctype == 'Company' and self.native_company_denied:
            return False
        return self.native

    def quiet_native_permission(self, doctype, ptype, doc=None, user=None, raise_exception=True):
        self.assertFalse(raise_exception)
        self.native_checks.append((doctype, doc.name if doc is not None else None, user))
        return self.f.has_permission(doctype, ptype, doc=doc, user=user)

    def get_value(self, doctype, name, field):
        if isinstance(name, dict):
            return next((row.get(field) for row in self.data.get(doctype, {}).values()
                         if all(row.get(k) == v for k, v in name.items())), None)
        return self.data.get(doctype, {}).get(name, {}).get(field)

    def query(self, doctype, filters=None, pluck=None, limit_start=0, limit_page_length=0, or_filters=None, **kw):
        def match(row, key, value):
            return row.get(key) in value[1] if isinstance(value, list) and value[0] == 'in' else row.get(key) == value
        values = [row for row in self.data.get(doctype, {}).values()
                  if all(match(row, k, v) for k, v in (filters or {}).items())]
        if or_filters:
            values = [row for row in values if any(value.strip('%').lower() in str(row.get(key) or '').lower()
                                                     for key, op, value in or_filters)]
        values = sorted(values, key=lambda row: row.name)
        values = values[limit_start:limit_start + limit_page_length] if limit_page_length else values[limit_start:]
        return [row.get(pluck) for row in values] if pluck else values

    def lock_plan(self, sql, name):
        self.sql.append((sql, name))
        if self.lock:
            self.lock.acquire()

    def listing(self, **values):
        return self.ns.list_dispatch_approvals('TOKEN', **values)

    def review(self):
        return self.ns.review_dispatch_approval(self.plan.name, 'TOKEN')

    def approve(self, review_hash=None):
        return self.ns.approve_dispatch_approval(self.plan.name,
            review_hash or self.review()['review_hash'], 'REQUEST-1', 'TOKEN')

    def test_mirrored_supervisor_lists_and_reviews_without_native_role_grants(self):
        result = self.listing()
        self.assertEqual([r['name'] for r in result['rows']], ['DPL-1'])
        self.assertEqual(result['rows'][0]['signal_type'], 'Dispatch Approval')
        self.assertEqual(result['rows'][0]['permission_mode'], 'Mirrored ERP Roles')
        self.assertEqual(self.review()['lines'][0]['requested_qty'], 24)
        self.assertFalse(self.native)

    def test_approval_reuses_locked_transition_and_records_actual_actor_once(self):
        digest = self.review()['review_hash']
        first = self.approve(digest)
        second = self.approve(digest)
        self.assertFalse(first['already_approved'])
        self.assertTrue(second['already_approved'])
        self.assertEqual(self.plan.state, 'Approved')
        self.assertEqual(len(self.events), 1)
        self.assertEqual(self.events[0][1]['operator'], 'SUP')
        self.assertEqual(self.events[0][1]['operator_session'], 'KOS-SUP')
        self.assertIn('for update', self.sql[0][0])

    def test_bad_session_inactive_employee_and_changed_identity_are_denied(self):
        with self.assertRaises(PermissionError):
            self.ns.review_dispatch_approval('DPL-1', 'INVALID')
        self.data['Employee']['SUP'].status = 'Left'
        with self.assertRaises(PermissionError): self.listing()
        self.data['Employee']['SUP'].status = 'Active'
        self.session.employee = 'OTHER'
        with self.assertRaises(PermissionError): self.listing()

    def test_regular_operator_and_supervisor_without_override_are_denied(self):
        self.operator.kanban_role = 'Operator'
        with self.assertRaises(PermissionError): self.listing()
        self.operator.kanban_role = 'Supervisor'; self.operator.can_override = 0
        with self.assertRaises(PermissionError): self.review()

    def test_responsibility_restricts_list_direct_review_and_approval(self):
        digest = self.review()['review_hash']
        self.operator.responsibilities = [Row(responsibility='Other team')]
        self.assertEqual(self.listing()['rows'], [])
        with self.assertRaises(PermissionError): self.review()
        with self.assertRaises(PermissionError): self.approve(digest)
        self.operator.view_all_responsibilities = 1
        self.assertEqual(len(self.listing()['rows']), 1)

    def test_company_user_permissions_apply_to_list_and_direct_paths(self):
        self.allowed_companies = [{'doc': 'Company B'}]
        self.assertEqual(self.listing()['rows'], [])
        with self.assertRaises(PermissionError): self.review()

    def test_company_restriction_applicable_for_plan_is_preserved(self):
        self.allowed_companies = [{'doc': 'Company B', 'applicable_for': PLAN}]
        self.assertEqual(self.listing()['rows'], [])

    def test_mirror_only_supervisor_still_requires_explicit_company_opt_in(self):
        self.setup.allow_dispatch_approvals = 0
        self.assertEqual(self.listing()['rows'], [])
        with self.assertRaises(PermissionError): self.review()

    def native_operator(self):
        self.native = True
        self.operator.erp_bridge_roles = []

    def test_native_supervisor_lists_reviews_and_approves_with_bridge_enabled_without_mirror(self):
        self.native_operator()
        self.executor_denied.update((PLAN, 'Company'))
        self.data['User']['private@example.com'].enabled = 0
        result = self.listing()
        self.assertEqual([row['name'] for row in result['rows']], ['DPL-1'])
        self.assertEqual(result['rows'][0]['permission_mode'], 'Native ERP User')
        review = self.review()
        self.assertEqual(review['permission_mode'], 'Native ERP User')
        self.assertEqual(review['lines'][0]['requested_qty'], 24)
        self.assertFalse(self.approve(review['review_hash'])['already_approved'])
        self.assertTrue(self.approve(review['review_hash'])['already_approved'])
        self.assertEqual(len(self.events), 1)
        self.assertEqual(self.events[0][1]['operator'], 'SUP')
        self.assertEqual(self.f.session.user, self.session.terminal_user)
        self.assertIn((PLAN, self.plan.name, self.session.terminal_user), self.native_checks)
        self.assertIn(('Company', self.plan.company, self.session.terminal_user), self.native_checks)

    def test_matching_mirror_read_denial_cannot_use_broader_native_permissions(self):
        self.native = True
        self.meta[PLAN].permissions = [Row(role='Stock Manager', read=1)]
        self.assertEqual(self.listing()['rows'], [])
        with self.assertRaisesRegex(PermissionError, 'Mirrored ERP roles need Read'): self.review()
        with self.assertRaises(PermissionError): self.approve('HASH')
        self.assertFalse(self.events)

    def test_matching_mirror_field_and_executor_denials_cannot_use_native_permissions(self):
        self.native = True
        self.fields['requested_qty'].permlevel = 1
        with self.assertRaisesRegex(PermissionError, 'selected roles cannot read'): self.review()
        self.fields['requested_qty'].permlevel = 0
        self.executor_denied.add(PLAN)
        self.assertEqual(self.listing()['rows'], [])
        with self.assertRaisesRegex(PermissionError, 'private execution user'): self.review()
        self.assertFalse(self.events)

    def test_native_supervisor_keeps_company_and_dispatch_responsibility_checks(self):
        self.native_operator(); digest = self.review()['review_hash']
        self.allowed_companies = [{'doc': 'Company B', 'applicable_for': PLAN}]
        self.assertEqual(self.listing()['rows'], [])
        with self.assertRaisesRegex(PermissionError, 'Company'): self.approve(digest)
        self.allowed_companies = []
        self.operator.responsibilities = [Row(responsibility='Other team')]
        self.assertEqual(self.listing()['rows'], [])
        with self.assertRaisesRegex(PermissionError, 'responsibility'): self.review()
        with self.assertRaisesRegex(PermissionError, 'responsibility'): self.approve(digest)
        self.assertFalse(self.events)
        self.operator.view_all_responsibilities = 1
        self.assertEqual(len(self.listing()['rows']), 1)

    def test_native_permission_revocation_blocks_next_approval(self):
        self.native_operator(); digest = self.review()['review_hash']
        self.native_link_denied = True
        self.assertEqual(self.listing()['rows'], [])
        with self.assertRaisesRegex(PermissionError, 'Native Read'): self.approve(digest)
        self.assertEqual(self.plan.state, 'Awaiting Approval')
        self.assertFalse(self.events)

    def test_native_plan_read_needs_exact_company_read_without_borrowing_executor(self):
        self.native_operator(); self.native_company_denied = True
        self.assertEqual(self.listing()['rows'], [])
        with self.assertRaisesRegex(PermissionError, 'Native Read'): self.review()
        with self.assertRaises(PermissionError): self.approve('HASH')
        self.assertFalse(self.events)

    def test_native_field_restrictions_still_protect_parent_and_line_projection(self):
        self.native_operator(); self.fields['customer'].permlevel = 1
        self.assertEqual(self.listing()['rows'], [])
        with self.assertRaises(PermissionError): self.review()
        self.fields['customer'].permlevel = 0; self.fields['requested_qty'].permlevel = 1
        with self.assertRaises(PermissionError): self.approve('HASH')
        self.assertFalse(self.events)

    def test_native_authority_requires_real_http_terminal_not_worker_or_mobile_context(self):
        self.native_operator()
        for field, original, replacement in [('request', self.f.local.request, None),
                                               ('cfg_mobile_actor', None, Row(employee='SUP'))]:
            self.f.local[field] = replacement
            with self.assertRaisesRegex(PermissionError, 'Native Read'): self.review()
            self.assertEqual(self.listing()['rows'], [])
            self.f.local[field] = original
        self.f.session.user = 'private@example.com'
        with self.assertRaisesRegex(PermissionError, 'Native Read'): self.approve('HASH')
        self.assertFalse(self.events)

    def test_another_permission_bridge_actor_cannot_select_native_dispatch_authority(self):
        self.native_operator(); marker = model.ACTOR.set({'executor': 'private@example.com'})
        try:
            with self.assertRaisesRegex(PermissionError, 'Native Read'): self.review()
            self.assertEqual(self.listing()['rows'], [])
        finally:
            model.ACTOR.reset(marker)

    def test_out_of_scope_or_expired_mirrors_do_not_disable_independent_native_rights(self):
        self.native = True
        assignment = self.operator.erp_bridge_roles[0]
        for mutation in ({'company': 'Company B'}, {'responsibility': 'Other team'},
                         {'operation': 'Other operation'}, {'workstation': 'Other station'},
                         {'effective_until': '2026-12-10'}):
            original = dict(assignment); assignment.update(mutation)
            self.assertEqual(self.review()['permission_mode'], 'Native ERP User')
            assignment.clear(); assignment.update(original)
        self.data['Role']['Dispatch Supervisor'].disabled = 1
        self.assertEqual(self.review()['permission_mode'], 'Native ERP User')

    def test_native_roles_do_not_replace_supervisor_override_or_employee_checks(self):
        self.native_operator()
        for row, field, value in [(self.operator, 'kanban_role', 'Operator'),
                                  (self.operator, 'can_override', 0),
                                  (self.data['Employee']['SUP'], 'status', 'Left'),
                                  (self.session, 'employee', 'OTHER'), (self.session, 'active', 0)]:
            original = row[field]; row[field] = value
            with self.assertRaises(PermissionError): self.listing()
            with self.assertRaises(PermissionError): self.approve('HASH')
            row[field] = original
        self.assertFalse(self.events)

    def test_native_existing_manager_uses_native_permissions_when_bridge_off(self):
        self.setup.allow_dispatch_approvals = 0; self.native = True
        self.assertEqual(self.review()['permission_mode'], 'Native ERP User')
        self.native_link_denied = True
        self.assertEqual(self.listing()['rows'], [])
        with self.assertRaises(PermissionError): self.review()

    def test_mirror_expiry_disabled_role_and_scoped_mismatch_take_effect_next_request(self):
        assignment = self.operator.erp_bridge_roles[0]
        for mutation in ({'effective_until': '2026-12-10'}, {'operation': 'Other'}, {'workstation': 'Elsewhere'}):
            old = dict(assignment); assignment.update(mutation)
            with self.assertRaises(PermissionError): self.review()
            assignment.clear(); assignment.update(old)
        self.data['Role']['Dispatch Supervisor'].disabled = 1
        with self.assertRaises(PermissionError): self.review()

    def test_revoking_mirror_or_executor_access_after_review_blocks_approval(self):
        digest = self.review()['review_hash']
        self.executor_denied.add(PLAN)
        with self.assertRaises(PermissionError): self.approve(digest)
        self.executor_denied.clear(); self.operator.erp_bridge_roles = []
        with self.assertRaises(PermissionError): self.approve(digest)
        self.assertEqual(self.plan.state, 'Awaiting Approval'); self.assertFalse(self.events)

    def test_executor_must_be_enabled_private_system_user(self):
        user = self.data['User']['private@example.com']
        for key, value in [('enabled', 0), ('user_type', 'Website User'), ('name', 'Administrator')]:
            old = user[key]; user[key] = value
            with self.assertRaises(PermissionError): self.review()
            user[key] = old

    def test_field_level_and_child_read_denials_are_enforced(self):
        self.fields['customer'].permlevel = 1
        self.assertEqual(self.listing()['rows'], [])
        self.fields['customer'].permlevel = 0
        self.fields['requested_qty'].permlevel = 1
        self.assertEqual(len(self.listing()['rows']), 1)
        with self.assertRaises(PermissionError): self.review()

    def test_administrator_terminal_does_not_bypass_mirror_field_ceiling(self):
        self.session.terminal_user = 'Administrator'
        self.fields['requested_qty'].permlevel = 1
        with self.assertRaises(PermissionError): self.review()

    def test_changed_quantities_or_policy_require_a_fresh_review(self):
        digest = self.review()['review_hash']; self.plan.lines[0].requested_qty = 25
        with self.assertRaisesRegex(ValueError, 'changed after review'): self.approve(digest)
        self.plan.lines[0].requested_qty = 24; self.plan.profile_snapshot_hash = 'REVISED'
        with self.assertRaisesRegex(ValueError, 'changed after review'): self.approve(digest)
        self.assertFalse(self.events)

    def test_changed_policy_payload_without_recomputed_hash_requires_fresh_review(self):
        digest = self.review()['review_hash']; self.plan.profile_snapshot_json = '{"changed":true}'
        with self.assertRaisesRegex(ValueError, 'changed after review'): self.approve(digest)
        self.assertFalse(self.events)

    def test_cancelled_or_other_lifecycle_state_cannot_be_approved(self):
        for state in ('Draft', 'Cancelled', 'Loading', 'Reconciled'):
            self.plan.state = state
            self.assertFalse(self.review()['can_approve'])
            with self.assertRaisesRegex(ValueError, 'not awaiting approval'): self.approve()

    def test_filters_and_candidate_pagination_do_not_leak_unreadable_records(self):
        for n in range(2, 5):
            row = Row(self.plan); row.name = 'DPL-' + str(n); self.data[PLAN][row.name] = row
        first = self.listing(page_length=2)
        self.assertEqual(len(first['rows']), 2); self.assertEqual(first['next_start'], 2)
        second = self.listing(page_length=2, start=2)
        self.assertEqual(len(second['rows']), 2); self.assertIsNone(second['next_start'])
        self.assertEqual(self.listing(priority='High')['rows'], [])
        self.assertEqual(len(self.listing(search='KTRIP-1')['rows']), 4)
        with self.assertRaises(ValueError): self.listing(priority='Invalid')

    def test_projection_excludes_confidential_document_and_credentials(self):
        data = self.review()
        self.assertNotIn('private_secret', data)
        self.assertNotIn('profile_snapshot_hash', data)
        self.assertNotIn('erp_bridge_roles', data)
        self.assertNotIn('operator_session', data)
        self.assertNotIn('name', data['lines'][0])

    def test_passive_refresh_does_not_renew_operator_inactivity(self):
        self.listing(); self.assertFalse(self.touches[-1])
        self.listing(interactive=1); self.assertTrue(self.touches[-1])
        self.review(); self.assertTrue(self.touches[-1])

    def test_existing_logistics_approval_still_uses_same_transition_and_response(self):
        scope = self.planning.approve_dispatch_plan.__globals__
        scope['require_operator'] = lambda token: (self.operator, self.session)
        scope['get_dispatch_plan'] = lambda name, token: dict(name=name, state=self.plan.state)
        first = self.planning.approve_dispatch_plan(self.plan.name, 'REQUEST-1', 'TOKEN')
        self.assertEqual(first['state'], 'Approved')
        self.planning.approve_dispatch_plan(self.plan.name, 'REQUEST-1', 'TOKEN')
        self.assertEqual(len(self.events), 1)

    def test_override_revocation_after_review_is_immediate(self):
        digest = self.review()['review_hash']; self.operator.can_override = 0
        with self.assertRaises(PermissionError): self.approve(digest)
        self.assertFalse(self.events)

    def test_missing_event_token_never_changes_state(self):
        with self.assertRaises(ValueError):
            self.ns.approve_dispatch_approval(self.plan.name, self.review()['review_hash'], '', 'TOKEN')
        self.assertEqual(self.plan.state, 'Awaiting Approval')

    def test_company_and_plan_read_grants_are_both_required(self):
        self.executor_denied.add('Company')
        with self.assertRaises(PermissionError): self.review()
        self.executor_denied.clear()
        self.meta['Company'] = Row(permissions=[], get_field=lambda name: self.fields.get(name))
        with self.assertRaises(PermissionError): self.review()

    def test_cross_company_plan_cannot_use_another_company_bridge(self):
        self.plan.company = 'Company B'
        self.assertEqual(self.listing()['rows'], [])
        with self.assertRaises(PermissionError): self.review()

    def test_generic_company_read_does_not_broaden_mirror_only_candidate_query(self):
        native = self.f.has_permission
        self.f.has_permission = lambda doctype, ptype, doc=None, user=None: (
            True if doctype == 'Company' else native(doctype, ptype, doc, user))
        self.assertEqual(self.ns._companies(self.operator, self.session), ['Company A'])

    def test_dispatch_only_terminal_does_not_receive_other_supervisor_queues(self):
        auth = types.ModuleType('cfg_kanban.services.operator_auth')
        checked = []
        auth._require_terminal_user = lambda: checked.append(True)
        centre = functions('api/supervisor.py', dict(frappe=self.f, cint=lambda x: int(x or 0)))
        with patch.dict(sys.modules, {auth.__name__: auth}):
            result = centre.get_action_centre()
        self.assertTrue(checked)
        self.assertTrue(all(value == [] for key, value in result.items() if key not in ('counts', 'permissions', 'message')))
        self.assertTrue(all(not value for value in result['permissions'].values()))

    def test_page_and_bridge_metadata_are_opt_in_without_native_role_grants(self):
        root = ROOT / 'cfg_kanban'
        page = json.loads((root / 'page/kanban_supervisor/kanban_supervisor.json').read_text())
        self.assertIn('Kanban Terminal', {r['role'] for r in page['roles']})
        bridge = json.loads((root / 'doctype/cfg_kanban_permission_bridge/cfg_kanban_permission_bridge.json').read_text())
        field = next(row for row in bridge['fields'] if row['fieldname'] == 'allow_dispatch_approvals')
        self.assertEqual(field['default'], '0')

    def test_two_supervisors_serialized_by_plan_lock_emit_one_approval_event(self):
        digest = self.review()['review_hash']; self.lock = threading.Lock()
        results = []; failures = []
        def transaction():
            try: results.append(self.approve(digest))
            except Exception as failure: failures.append(failure)
            finally: self.lock.release()
        threads = [threading.Thread(target=transaction) for _ in range(2)]
        for thread in threads: thread.start()
        for thread in threads: thread.join(5)
        self.assertFalse(failures); self.assertEqual(len(results), 2)
        self.assertEqual(len(self.events), 1)
        self.assertEqual(sorted(r['already_approved'] for r in results), [False, True])


if __name__ == '__main__':
    unittest.main()
