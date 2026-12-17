"""Exercise the real operator lifecycle with separate authenticated browser SIDs.

SQL row-lock behavior is modelled in memory; no site, stock or real cookie is used.
Native multi-tablet acceptance is recorded in TEST_PARALLEL_OPERATOR_SESSIONS.md.
"""
import contextlib
import contextvars
import datetime as dt
import hashlib
import hmac
import json
import secrets
import sys
import threading
import types
import unittest
from unittest.mock import patch
from cfg_kanban.tests.test_network_display import Row, load


class SessionRow(Row):
    def insert(self, **kwargs):
        self.name = 'KOS-TEST-' + str(len(self.fixture.sessions) + 1)
        self.fixture.sessions[self.name] = self
        return self

    def db_set(self, values, **kwargs):
        self.update(values)
        self.fixture.writes.append((self.name, dict(values)))


class TerminalFixture:
    USER = 'shared-terminal@example.invalid'

    def __init__(self):
        self.now = dt.datetime(2026, 12, 7, 10)
        self.timeout = 15; self.sessions = {}; self.writes = []; self.sql_calls = []
        self.serial = threading.RLock(); self.local = threading.local()
        self.profiles = {f'P{i}': Row(name=f'P{i}', employee=f'EMP-{i}', active=1,
            kanban_role='Operator', pin_required=0, can_start=1, can_complete=1,
            responsibilities=[], allowed_operations=[], allowed_workstations=[]) for i in range(10)}
        self.badges = {hashlib.sha256(f'BADGE-{i}'.encode()).hexdigest(): f'P{i}' for i in range(10)}
        self.driver = types.ModuleType('cfg_kanban.services.driver_bridge_policy')
        self.driver.ACTOR = contextvars.ContextVar('test-driver-actor', default=None)
        self.mobile = types.ModuleType('cfg_kanban.services.mobile_identity')
        self.mobile.ACTOR = contextvars.ContextVar('test-mobile-actor', default=None)
        self.mobile.worker_operator = lambda *a, **kw: ('private-mobile', 'session')
        authority = types.ModuleType('cfg_kanban.services.authority')
        authority.resolve_authorities = lambda p: dict(roles=[], capabilities=[], legacy_fallback_active=False)
        self.modules = patch.dict(sys.modules, {m.__name__: m for m in (self.driver, self.mobile, authority)})
        self.modules.start()
        f = self.f = Row(session=threading.local(), local=self.local,
            get_doc=self.get_doc, get_roles=lambda user: ['Kanban Terminal'], throw=self.throw,
            db=Row(get_value=self.get_value, get_single_value=self.single, sql=self.sql), _dict=Row)
        self.source = load('services/operator_auth.py', dict(frappe=f, hashlib=hashlib, hmac=hmac,
            secrets=secrets, cint=lambda v: int(v or 0), get_datetime=lambda v: v,
            now_datetime=lambda: self.now, add_to_date=lambda v, minutes: v + dt.timedelta(minutes=minutes)))

    def close(self):
        self.modules.stop()

    @staticmethod
    def throw(message): raise ValueError(message)

    @contextlib.contextmanager
    def browser(self, browser, user=USER, http=True):
        self.f.session.user = user; self.f.session.sid = browser
        self.local.request = object() if http else None; self.local.held = []
        self.local.session_obj = Row(sid=browser,user=user) if http else None
        try: yield
        finally:
            for lock in reversed(self.local.held): lock.release()
            self.local.request = None; self.local.session_obj = None

    def single(self, doctype, field):
        return self.timeout if field == 'operator_session_timeout_minutes' else 1

    def get_value(self, doctype, filters, field, **kwargs):
        if doctype == 'CFG Kanban Operator Profile': return self.badges.get(filters['qr_token_hash'])
        if doctype == 'Employee':
            if isinstance(field, list): return Row(name=filters, employee_name=filters + ' Name', status='Active')
            return 'Active' if field == 'status' else filters + ' Name'
        if doctype == 'CFG Kanban Operator Session':
            return next((s.name for s in self.sessions.values() if all(s.get(k) == v for k, v in filters.items())), None)
        raise AssertionError((doctype, filters, field))

    def get_doc(self, doctype, name=None, **kwargs):
        if isinstance(doctype, dict):
            row = SessionRow(doctype); object.__setattr__(row, 'fixture', self); return row
        if doctype == 'CFG Kanban Operator Session': return self.sessions[name]
        if doctype == 'CFG Kanban Operator Profile': return self.profiles[name]
        raise AssertionError((doctype, name))

    def sql(self, query, args, **kwargs):
        self.sql_calls.append((query, args))
        if '`tabUser`' in query:
            self.serial.acquire(); self.local.held.append(self.serial); return []
        if '`tabCFG Kanban Operator Session`' in query:
            assert 'FOR UPDATE' in query and 'terminal_browser_hash=%s' in query
            user, scope = args
            return [Row(name=s.name) for s in self.sessions.values()
                if s.active and s.terminal_user == user and s.terminal_browser_hash == scope]
        raise AssertionError(query)

    def login(self, badge=0, station=None):
        return self.source['open_session'](f'BADGE-{badge}', station=station)

    def token_row(self, result):
        digest = hashlib.sha256(result['session_token'].encode()).hexdigest()
        return next(s for s in self.sessions.values() if s.session_token_hash == digest)


class OperatorTerminalIsolationTests(unittest.TestCase):
    def setUp(self):
        self.e = TerminalFixture(); self.addCleanup(self.e.close)

    def test_ten_tablets_share_one_erp_account_without_ending_each_other(self):
        results = []
        for i in range(10):
            with self.e.browser(f'ERP-BROWSER-{i}'):
                results.append(self.e.login(i))
        self.assertEqual(sum(bool(s.active) for s in self.e.sessions.values()), 10)
        self.e.now += dt.timedelta(minutes=2)
        for i, result in enumerate(results):
            with self.e.browser(f'ERP-BROWSER-{i}'):
                self.assertTrue(self.e.source['session_health'](result['session_token'])['active'])
                profile, session = self.e.source['require_operator'](result['session_token'], 'start')
                self.assertEqual(profile.employee, f'EMP-{i}')
                self.assertEqual(session.expires_on, self.e.now + dt.timedelta(minutes=15))
        self.assertEqual(sum(bool(s.active) for s in self.e.sessions.values()), 10)
        self.assertFalse(any(values.get('end_reason') for name, values in self.e.writes))

    def test_same_station_and_same_employee_on_different_tablets_are_independent(self):
        for i in range(10):
            with self.e.browser(f'BROWSER-{i}'): self.e.login(0, station='Packing')
        self.assertEqual(len(self.e.sessions), 10)
        self.assertTrue(all(s.active and s.station == 'Packing' for s in self.e.sessions.values()))

    def test_switch_is_local_even_when_station_is_changed_or_removed(self):
        with self.e.browser('TABLET-A'): first = self.e.login(0, station='Packing')
        with self.e.browser('TABLET-B'): other = self.e.login(1, station='Packing')
        with self.e.browser('TABLET-A'):
            replacement = self.e.login(2)
            self.assertEqual(self.e.source['session_health'](first['session_token'])['code'], 'SWITCHED')
            self.assertTrue(self.e.source['session_health'](replacement['session_token'])['active'])
        self.assertTrue(self.e.token_row(other).active)
        self.assertEqual(self.e.token_row(first).end_reason, 'Operator Switched')

    def test_logout_cannot_end_a_different_tablet_or_learn_its_operator(self):
        with self.e.browser('TABLET-A'): first = self.e.login(0)
        with self.e.browser('TABLET-B'):
            second = self.e.login(1)
            health = self.e.source['session_health'](first['session_token'])
            self.assertEqual(health['code'], 'WRONG_BROWSER'); self.assertNotIn('employee', health)
            before = len(self.e.writes)
            for function in ('require_operator', 'close_session'):
                with self.assertRaisesRegex(ValueError, 'different browser'):
                    self.e.source[function](first['session_token'])
            self.assertEqual(len(self.e.writes), before)
            self.e.source['close_session'](second['session_token'])
        self.assertTrue(self.e.token_row(first).active); self.assertFalse(self.e.token_row(second).active)

    def test_erp_login_change_requires_reidentification_without_closing_the_old_browser(self):
        with self.e.browser('ERP-OLD'): result = self.e.login()
        with self.e.browser('ERP-NEW'):
            self.assertEqual(self.e.source['session_health'](result['session_token'])['code'], 'WRONG_BROWSER')
            with self.assertRaisesRegex(ValueError, 'different browser'): self.e.source['require_operator'](result['session_token'])
        self.assertTrue(self.e.token_row(result).active)

    def test_idle_expiry_remains_individual_and_successful_work_renews_only_its_session(self):
        with self.e.browser('A'): first = self.e.login(0)
        with self.e.browser('B'): other = self.e.login(1)
        self.e.now += dt.timedelta(minutes=10)
        with self.e.browser('A'): self.e.source['require_operator'](first['session_token'], 'start')
        self.e.now += dt.timedelta(minutes=6)
        with self.e.browser('B'):
            self.assertEqual(self.e.source['session_health'](other['session_token'])['code'], 'EXPIRED')
            with self.assertRaisesRegex(ValueError, 'inactivity'): self.e.source['require_operator'](other['session_token'])
        with self.e.browser('A'): self.assertTrue(self.e.source['session_health'](first['session_token'])['active'])

    def test_passive_polls_and_denied_work_do_not_extend_idle_expiry(self):
        with self.e.browser('A'):
            result = self.e.login(); saved = self.e.token_row(result).expires_on
            self.e.now += dt.timedelta(minutes=2)
            self.e.source['require_operator'](result['session_token'], touch_activity=False)
            self.e.source['session_health'](result['session_token'])
            self.e.profiles['P0'].can_start = 0
            with self.assertRaises(ValueError): self.e.source['require_operator'](result['session_token'], 'start')
            self.assertEqual(self.e.token_row(result).expires_on, saved)

    def test_permissions_and_workstation_constraints_remain_in_force(self):
        with self.e.browser('A'):
            result = self.e.login()
            self.e.profiles['P0'].allowed_workstations = [Row(workstation='PACK')]
            with self.assertRaisesRegex(ValueError, 'workstation'): self.e.source['require_operator'](result['session_token'], 'start', workstation='MIX')
            self.e.profiles['P0'].active = 0
            self.assertEqual(self.e.source['session_health'](result['session_token'])['code'], 'PROFILE_INACTIVE')
            with self.assertRaisesRegex(ValueError, 'inactive'): self.e.source['require_operator'](result['session_token'])

    def test_same_account_context_change_before_scan_does_not_break_the_next_request(self):
        with self.e.browser('AUTHENTICATED-A'):
            self.e.f.session.sid=self.e.USER  # Frappe set_user(same_user) working context.
            result=self.e.login()
        with self.e.browser('AUTHENTICATED-A'):
            self.assertTrue(self.e.source['session_health'](result['session_token'])['active'])
            self.assertEqual(self.e.source['require_operator'](result['session_token'])[0].employee,'EMP-0')
    def test_same_account_context_change_after_scan_keeps_the_original_browser_binding(self):
        with self.e.browser('AUTHENTICATED-A'):result=self.e.login()
        with self.e.browser('AUTHENTICATED-A'):
            self.e.f.session.sid=self.e.USER
            self.assertTrue(self.e.source['session_health'](result['session_token'])['active'])
            self.e.source['require_operator'](result['session_token'],'start')
    def test_mutable_username_context_does_not_merge_two_tablets(self):
        with self.e.browser('AUTHENTICATED-A'):
            self.e.f.session.sid=self.e.USER;first=self.e.login(0)
        with self.e.browser('AUTHENTICATED-B'):
            self.e.f.session.sid=self.e.USER;second=self.e.login(1)
            self.assertEqual(self.e.source['session_health'](first['session_token'])['code'],'WRONG_BROWSER')
            with self.assertRaisesRegex(ValueError,'different browser'):
                self.e.source['require_operator'](first['session_token'])
        self.assertTrue(self.e.token_row(first).active);self.assertTrue(self.e.token_row(second).active)
        self.assertNotEqual(self.e.token_row(first).terminal_browser_hash,self.e.token_row(second).terminal_browser_hash)
    def test_different_authenticated_user_cannot_create_a_browser_binding(self):
        with self.e.browser('AUTHENTICATED-A'):
            self.e.local.session_obj.user='OTHER-AUTHENTICATED-USER'
            with self.assertRaisesRegex(ValueError,'ERP browser session could not be verified'):self.e.login()
        self.assertFalse(self.e.sessions)
    def test_missing_or_guest_authenticated_sid_cannot_fall_back_to_mutable_context(self):
        for sid in (None,'','Guest',self.e.USER):
            with self.subTest(sid=sid),self.e.browser('MUTABLE-FALLBACK'):
                self.e.local.session_obj.sid=sid
                with self.assertRaisesRegex(ValueError,'ERP browser session could not be verified'):self.e.login()
        self.assertFalse(self.e.sessions)
    def test_legacy_http_context_uses_only_an_opaque_sid_when_no_session_object_exists(self):
        with self.e.browser('LEGACY-A'):
            self.e.local.session_obj=None;result=self.e.login()
            self.assertTrue(self.e.source['session_health'](result['session_token'])['active'])
        with self.e.browser('LEGACY-B'):
            self.e.local.session_obj=None;self.e.f.session.sid=self.e.USER
            with self.assertRaisesRegex(ValueError,'ERP browser session could not be verified'):self.e.login(1)
        self.assertTrue(self.e.token_row(result).active)
    def test_invalid_new_browser_binding_never_closes_existing_tablet_sessions(self):
        with self.e.browser('AUTHENTICATED-A'):first=self.e.login(0)
        with self.e.browser('AUTHENTICATED-B'):
            self.e.local.session_obj.sid=None
            with self.assertRaisesRegex(ValueError,'ERP browser session could not be verified'):self.e.login(1)
        self.assertTrue(self.e.token_row(first).active);self.assertEqual(len(self.e.sessions),1)
    def test_actual_erp_session_rotation_still_requires_a_new_operator_scan(self):
        with self.e.browser('AUTHENTICATED-A'):first=self.e.login()
        with self.e.browser('AUTHENTICATED-REPLACEMENT'):
            self.e.f.session.sid='AUTHENTICATED-A'  # A stale working value cannot authorize the old token.
            self.assertEqual(self.e.source['session_health'](first['session_token'])['code'],'WRONG_BROWSER')
            with self.assertRaisesRegex(ValueError,'different browser'):
                self.e.source['close_session'](first['session_token'])
        self.assertTrue(self.e.token_row(first).active)

    def test_legacy_and_server_created_sessions_do_not_trigger_a_user_wide_logout(self):
        with self.e.browser(None, http=False): legacy = self.e.login(0, station='Packing')
        self.assertIsNone(self.e.token_row(legacy).terminal_browser_hash)
        with self.e.browser('NEW'):
            result = self.e.login(1, station='Packing')
            self.assertTrue(self.e.source['session_health'](legacy['session_token'])['active'])
        self.assertTrue(self.e.token_row(legacy).active)
        with self.e.browser(None, http=False): server = self.e.login(2)
        self.assertTrue(self.e.token_row(result).active); self.assertTrue(self.e.token_row(server).active)

    def test_trusted_server_and_private_mobile_actor_validation_remain_available(self):
        with self.e.browser('A'): result = self.e.login()
        with self.e.browser(None, http=False):
            profile, session = self.e.source['require_operator'](result['session_token'], 'start')
            self.assertEqual(profile.employee, 'EMP-0')
        mark = self.e.mobile.ACTOR.set({'private':True})
        try:
            with self.e.browser(None, user='private-worker', http=False):
                self.assertEqual(self.e.source['require_operator'](None, 'start'), ('private-mobile','session'))
        finally: self.e.mobile.ACTOR.reset(mark)

    def test_browser_scope_does_not_replace_employee_or_erp_user_checks(self):
        with self.e.browser('A'): result = self.e.login()
        with self.e.browser('A', user='different-user@example.invalid'):
            self.assertEqual(self.e.source['session_health'](result['session_token'])['code'], 'WRONG_TERMINAL')
            with self.assertRaisesRegex(ValueError, 'terminal login'): self.e.source['require_operator'](result['session_token'])

    def test_only_a_hash_is_stored_and_no_browser_hash_or_raw_sid_is_returned(self):
        with self.e.browser('SYNTHETIC-ERP-SECRET'):
            result = self.e.login()
        row = self.e.token_row(result)
        self.assertEqual(row.terminal_browser_hash, hashlib.sha256(b'cfg-kanban-terminal-v1:SYNTHETIC-ERP-SECRET').hexdigest())
        self.assertNotIn('SYNTHETIC-ERP-SECRET', repr(row)); self.assertNotIn('terminal_browser_hash', repr(result))
        self.assertNotIn(row.terminal_browser_hash, repr(result))

    def test_concurrent_logins_serialize_switching_and_keep_ten_browsers_independent(self):
        for same_browser in (False, True):
            with self.subTest(same_browser=same_browser):
                self.e.sessions.clear(); barrier = threading.Barrier(10); errors = []
                def login(i):
                    try:
                        with self.e.browser('SHARED-BROWSER' if same_browser else f'BROWSER-{i}'):
                            barrier.wait(timeout=5); self.e.login(i, station='Packing')
                    except BaseException as error: errors.append(error)
                threads = [threading.Thread(target=login, args=(i,)) for i in range(10)]
                for thread in threads: thread.start()
                for thread in threads: thread.join(timeout=10); self.assertFalse(thread.is_alive())
                self.assertEqual(errors, []); self.assertEqual(len(self.e.sessions), 10)
                self.assertEqual(sum(bool(s.active) for s in self.e.sessions.values()), 1 if same_browser else 10)
                if same_browser: self.assertEqual(sum(s.end_reason == 'Operator Switched' for s in self.e.sessions.values()), 9)

    def test_development_proxy_switch_is_local_and_administrator_restriction_remains(self):
        with self.e.browser('A', user='Administrator'): first = self.e.source['open_development_proxy_session']('EMP-0')
        with self.e.browser('B', user='Administrator'): other = self.e.source['open_development_proxy_session']('EMP-1')
        with self.e.browser('A', user='Administrator'): replacement = self.e.source['open_development_proxy_session']('EMP-2')
        self.assertFalse(self.e.token_row(first).active); self.assertTrue(self.e.token_row(other).active)
        self.assertTrue(self.e.token_row(replacement).active)
        with self.e.browser('C'):
            with self.assertRaisesRegex(ValueError, 'Administrator'): self.e.source['open_development_proxy_session']('EMP-0')

    def test_no_live_native_or_business_transactions_are_created(self):
        with self.e.browser('A'): self.e.login()
        self.assertTrue(all(s.doctype == 'CFG Kanban Operator Session' for s in self.e.sessions.values()))
        self.assertTrue(all('FOR UPDATE' in sql for sql, args in self.e.sql_calls))


def browser_fixture_rpc():
    """Test-process protocol for the isolated Chrome browser acceptance runner."""
    fixture = TerminalFixture()
    try:
        for line in sys.stdin:
            try:
                request = json.loads(line); operation = request['operation']
                if operation == 'advance':
                    fixture.now += dt.timedelta(seconds=request['seconds']); result = dict(advanced=True)
                elif operation == 'count':
                    result = dict(active=sum(bool(s.active and s.expires_on > fixture.now) for s in fixture.sessions.values()))
                else:
                    with fixture.browser(request['browser']):
                        if operation == 'login': result = fixture.login(int(request['badge']), request.get('station'))
                        elif operation == 'health': result = fixture.source['session_health'](request.get('token'))
                        elif operation == 'status': result = fixture.source['get_session'](request.get('token'))
                        elif operation == 'logout': result = fixture.source['close_session'](request.get('token'))
                        elif operation == 'work':
                            profile, session = fixture.source['require_operator'](request.get('token'), 'start')
                            result = dict(employee=profile.employee)
                        else: raise ValueError('Unknown test operation')
                reply = dict(ok=True, result=result)
            except Exception as error:
                reply = dict(ok=False, message=str(error))
            print(json.dumps(reply, default=str), flush=True)
    finally: fixture.close()


if __name__ == '__main__':
    if '--rpc-fixture' in sys.argv: browser_fixture_rpc()
    else: unittest.main()
