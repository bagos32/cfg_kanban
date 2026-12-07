"""Execute the real health function with read-only database doubles."""
import ast
import hashlib
import hmac
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]


class TestOperatorSessionHealth(TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 5, 13, 10)
        self.session = SimpleNamespace(name="TEST-SESSION", terminal_user="shah@example.invalid",
            active=1, expires_on=self.now + timedelta(hours=1), development_proxy=0,
            operator_profile="TEST-PROFILE", end_reason=None)
        self.profile = SimpleNamespace(active=1)
        self.reads = []
        self.known = True
        self.bypass = 0
        self.roles = ["Kanban Terminal"]
        outer = self

        class DB:
            def get_value(_db, doctype, filters, field):
                outer.reads.append((doctype, filters, field))
                return "TEST-SESSION" if outer.known else None

            def get_single_value(_db, *_):
                return outer.bypass

        def doc(doctype, name):
            return self.session if doctype == "CFG Kanban Operator Session" else self.profile

        def throw(message):
            raise PermissionError(message)

        self.frappe = SimpleNamespace(db=DB(), session=SimpleNamespace(user="shah@example.invalid"),
            get_doc=doc, get_roles=lambda _: self.roles, throw=throw)
        self.env = {"frappe": self.frappe, "hashlib": hashlib, "hmac": hmac, "cint": lambda v: int(v or 0),
            "get_datetime": lambda v: v, "now_datetime": lambda: self.now}
        tree = ast.parse((ROOT / "services/operator_auth.py").read_text())
        selected = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in
            ("session_health", "credential_hash", "_require_terminal_user", "terminal_user_allowed", "_same_terminal_browser", "_terminal_browser_hash")]
        exec(compile(ast.Module(body=selected, type_ignores=[]), "operator_auth.py", "exec"), self.env)

    def check(self):
        return self.env["session_health"]("TEST-TOKEN")

    def test_active_limited_terminal_needs_no_document_or_employee_grant(self):
        result = self.check()
        self.assertEqual(result, dict(kind="cfg_operator_session_health", version=1, active=True, code="ACTIVE"))
        self.assertEqual(self.session.expires_on, self.now + timedelta(hours=1))
        self.assertEqual(self.session.active, 1)
        self.assertEqual(self.reads[0][1], {"session_token_hash": hashlib.sha256(b"TEST-TOKEN").hexdigest()})
        self.assertNotIn("TEST-TOKEN", str(result))
        self.assertNotIn("TEST-PROFILE", str(result))

    def test_unknown_missing_and_closed_tokens_are_invalid_without_identity_details(self):
        self.known = False
        self.assertEqual(self.check()["code"], "INACTIVE")
        self.assertEqual(self.env["session_health"](None)["code"], "MISSING")
        self.known = True
        self.session.active = 0
        self.assertEqual(self.check()["code"], "INACTIVE")
        self.session.end_reason = "Operator Switched"
        self.assertEqual(self.check()["code"], "SWITCHED")

    def test_wrong_terminal_is_invalid_and_cannot_learn_original_employee(self):
        self.session.terminal_user = "other@example.invalid"
        self.assertEqual(self.check()["code"], "WRONG_TERMINAL")
        self.assertNotIn("employee", self.check())

    def test_expiry_does_not_close_or_renew_the_saved_session(self):
        self.session.expires_on = self.now
        self.assertEqual(self.check()["code"], "EXPIRED")
        self.assertEqual(self.session.active, 1)
        self.assertIsNone(self.session.end_reason)
        self.assertEqual(self.session.expires_on, self.now)

    def test_profile_deactivation_and_disabled_development_proxy(self):
        self.profile.active = 0
        self.assertEqual(self.check()["code"], "PROFILE_INACTIVE")
        self.session.development_proxy = 1
        self.assertEqual(self.check()["code"], "DEVELOPMENT_DISABLED")
        self.frappe.session.user = self.session.terminal_user = "Administrator"
        self.bypass = 1
        self.assertTrue(self.check()["active"])

    def test_guest_or_removed_terminal_role_stays_rejected(self):
        self.frappe.session.user = "Guest"
        with self.assertRaises(PermissionError):
            self.check()
        self.frappe.session.user = "shah@example.invalid"
        self.roles = []
        with self.assertRaises(PermissionError):
            self.check()

    def test_failed_database_check_is_not_reported_as_invalid_login(self):
        self.frappe.get_doc = lambda *_: (_ for _ in ()).throw(PermissionError("Custom document check denied"))
        with self.assertRaises(PermissionError):
            self.check()

    def test_api_is_authenticated_and_exposes_only_fixed_health_service(self):
        source = (ROOT / "api/operator.py").read_text()
        tree = ast.parse(source)
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "operator_session_health")
        self.assertEqual(ast.unparse(fn.decorator_list[0]), "frappe.whitelist()")
        self.assertEqual(ast.unparse(fn.body[0]), "return session_health(operator_session_token)")
