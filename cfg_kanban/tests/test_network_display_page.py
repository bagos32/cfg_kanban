"""Page/controller bootstrap plus optional exact Frappe v15 compatibility probes.

Set CFG_FRAPPE_SOURCE to the installed frappe package (the folder containing
sessions.py/auth.py) to exercise its real discovery and CSRF method bodies. This
is an offline probe, not a claim that a full Frappe site/request has been run.
"""
import ast
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
FRAPPE_SOURCE = Path(os.environ.get('CFG_FRAPPE_SOURCE', ROOT.parent.parent / 'frappe' / 'frappe'))


def controller_context(token):
    path = ROOT / 'www' / 'kanban_display.py'
    tree = ast.parse(path.read_text())
    tree.body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
    getter = Mock(return_value=token)
    namespace = {'frappe': SimpleNamespace(sessions=SimpleNamespace(get_csrf_token=getter))}
    exec(compile(tree, str(path), 'exec'), namespace)
    context = SimpleNamespace()
    result = namespace['get_context'](context)
    return namespace, result, getter


def native_method(file, name, class_name=None, namespace=None):
    tree = ast.parse((FRAPPE_SOURCE / file).read_text())
    body = tree.body
    if class_name:
        body = next(n for n in body if isinstance(n, ast.ClassDef) and n.name == class_name).body
    function = next(n for n in body if isinstance(n, ast.FunctionDef) and n.name == name)
    function.decorator_list = []
    code = ast.Module(body=[function], type_ignores=[])
    namespace = namespace or {}
    exec(compile(code, str(FRAPPE_SOURCE / file), 'exec'), namespace)
    return namespace[name]


class NetworkDisplayPageTests(unittest.TestCase):
    def test_route_uses_the_python_name_frappe_actually_discovers(self):
        html = ROOT / 'www' / 'kanban-display.html'
        companion = html.with_name(html.stem.replace('-', '_') + '.py')
        self.assertTrue(companion.is_file(), 'Frappe normalizes hyphens to underscores for page controllers')
        self.assertFalse(html.with_suffix('.py').exists(), 'An ignored hyphenated controller must not remain')

    def test_discovered_controller_sets_no_cache_and_fresh_csrf(self):
        module, context, getter = controller_context('fresh-session-token')
        self.assertEqual(module['no_cache'], 1)
        self.assertEqual(context.no_cache, 1)
        self.assertEqual(context.csrf_token, 'fresh-session-token')
        getter.assert_called_once_with()

    def test_new_page_uses_current_session_token_after_session_changes(self):
        _, first, _ = controller_context('session-one')
        _, second, _ = controller_context('session-two')
        self.assertNotEqual(first.csrf_token, second.csrf_token)
        source = (ROOT / 'www' / 'kanban-display.html').read_text()
        self.assertIn('content="{{ csrf_token | e }}"', source)


@unittest.skipUnless((FRAPPE_SOURCE / 'auth.py').is_file() and (FRAPPE_SOURCE / 'template_page.py').is_file()
                     or ((FRAPPE_SOURCE / 'auth.py').is_file() and
                         (FRAPPE_SOURCE / 'website/page_renderers/template_page.py').is_file()),
                     'Provide CFG_FRAPPE_SOURCE for native page/CSRF compatibility probes')
class NativeDisplayBootstrapTests(unittest.TestCase):
    def test_native_frappe_finds_the_real_controller(self):
        file = 'template_page.py' if (FRAPPE_SOURCE / 'template_page.py').is_file() else 'website/page_renderers/template_page.py'
        discover = native_method(file, 'set_pymodule', 'TemplatePage', {'os': os})
        page = SimpleNamespace(template_path='www/kanban-display.html', app_path=str(ROOT), app='cfg_kanban')
        discover(page)
        self.assertEqual(page.pymodule_name, 'cfg_kanban.www.kanban_display')

    def test_native_csrf_rejects_missing_stale_token_and_accepts_controller_token(self):
        class CSRFTokenError(Exception):
            pass
        _, context, _ = controller_context('current-session-token')
        headers = {}
        def throw(message, error):
            raise error(message)
        frappe = SimpleNamespace(request=SimpleNamespace(method='POST'), conf=SimpleNamespace(ignore_csrf=False),
            session=SimpleNamespace(data=SimpleNamespace(csrf_token='current-session-token')),
            get_request_header=lambda name: headers.get(name), form_dict={}, flags=SimpleNamespace(),
            throw=throw, CSRFTokenError=CSRFTokenError)
        validate = native_method('auth.py', 'validate_csrf_token', 'HTTPRequest',
            {'frappe': frappe, 'UNSAFE_HTTP_METHODS': ('POST', 'PUT', 'PATCH', 'DELETE'), '_': lambda text: text})
        with self.assertRaises(CSRFTokenError):
            validate(None)
        headers['X-Frappe-CSRF-Token'] = 'old-session-token'
        with self.assertRaises(CSRFTokenError):
            validate(None)
        headers['X-Frappe-CSRF-Token'] = context.csrf_token
        validate(None)
        self.assertFalse(frappe.conf.ignore_csrf)

if __name__ == '__main__':
    unittest.main()
