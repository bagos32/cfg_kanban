"""Fixed stdin/stdout entrypoint, launched by the bridge with isolated Python (-I).

No Frappe import, database, shell, listener, credential output or Trip acceptance.
Preview output exists only in this process and its bounded pipe to the live publisher.
"""
import contextlib
from importlib.metadata import version
import json
import logging
import os
from pathlib import Path
import sys

# -I deliberately omits the script/project directory. Add only this trusted source root
# in the child; Google's libraries must still come from its separate venv site-packages.
if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from cfg_kanban.integrations import google_route_optimizer as google
from cfg_kanban.integrations import google_route_runtime as runtime
from cfg_kanban.integrations import google_journey_eta as eta


def _runtime_info():
    try:
        prefix = Path(sys.prefix).resolve()
        settings = {k.strip().lower(): v.strip().lower() for k, v in (
            line.split('=', 1) for line in (prefix / 'pyvenv.cfg').read_text().splitlines() if '=' in line)}
        if (not sys.flags.isolated or sys.prefix == sys.base_prefix
                or settings.get('include-system-site-packages') != 'false'
                or any(key.startswith(('AWS_', 'GOOGLE_', 'PYTHON')) for key in os.environ)):
            raise google.RouteOptimizationError('RUNTIME_CONFIGURATION')
        import google.auth as google_auth
        import requests
        for module in (google_auth, requests):
            Path(module.__file__).resolve().relative_to(prefix)
        if (version('google-auth') != runtime.GOOGLE_AUTH_VERSION
                or google_auth.__version__ != runtime.GOOGLE_AUTH_VERSION
                or version('requests') != runtime.REQUESTS_VERSION
                or requests.__version__ != runtime.REQUESTS_VERSION):
            raise google.RouteOptimizationError('DEPENDENCY')
        executable = str(Path(sys.executable).parent.resolve() / Path(sys.executable).name)
        return dict(python_executable=executable, python_prefix=str(prefix),
            google_auth_version=google_auth.__version__, requests_version=requests.__version__,
            helper_process_id=os.getpid(), isolated=True, system_site_packages=False)
    except google.RouteOptimizationError:
        raise
    except (ImportError, OSError, ValueError):
        raise google.RouteOptimizationError('DEPENDENCY') from None


def handle(message):
    if (not isinstance(message, dict) or type(message.get('protocol')) is not int
            or message['protocol'] != runtime.PROTOCOL):
        raise google.RouteOptimizationError('RUNTIME_PROTOCOL')
    operation = message.get('operation')
    if operation == 'inspect' and set(message) == {'protocol', 'operation'}:
        return dict(protocol=runtime.PROTOCOL, ok=True, operation=operation, runtime=_runtime_info())
    if operation not in ('validate', 'preview', 'eta') or set(message) != {'protocol', 'operation', 'project',
            'credentials_file', 'credential_fingerprint', 'model'}:
        raise google.RouteOptimizationError('RUNTIME_PROTOCOL')
    if operation == 'eta':
        eta.build_request(message['model'])
    else:
        google.build_request(message['model'], 'VALIDATE_ONLY' if operation == 'validate' else 'DEFAULT_SOLVE')
    configuration = google.read_configuration(dict(cfg_google_route_probe_enabled=1,
        cfg_google_route_project_id=message['project'], cfg_google_route_credentials_file=message['credentials_file']))
    if configuration['fingerprint'] != message['credential_fingerprint']:
        raise google.RouteOptimizationError('CONFIGURATION_CHANGED')
    info = _runtime_info()
    client = google.GoogleRouteOptimizer(configuration, require_imdsv2=True)
    if operation == 'validate':
        client.validate(message['model'])
        content = dict(validated=True)
    elif operation == 'eta':
        try:
            estimate = eta.parse_response(message['model'], client._post_body(eta.build_request(message['model'])))
        except google.RouteOptimizationError:
            raise
        except (ValueError, TypeError, KeyError):
            raise google.RouteOptimizationError('RESPONSE') from None
        content = dict(estimate=estimate)
    else:
        try:
            proposal = client.solve(message['model'])
            google.validate_proposal(message['model'], proposal)
        except google.RouteOptimizationError:
            raise
        except (ValueError, TypeError, KeyError):
            raise google.RouteOptimizationError('RESPONSE') from None
        content = dict(proposal=proposal)
    if not client.imdsv2_verified:
        raise google.RouteOptimizationError('AUTHENTICATION')
    return dict(protocol=runtime.PROTOCOL, ok=True, operation=operation,
        runtime=info, imdsv2_verified=True, **content)


def main():
    # SDK logs/tracebacks never enter the pipe, worker logs or RQ result.
    output = sys.stdout
    logging.disable(logging.CRITICAL)
    with open(os.devnull, 'w') as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        try:
            raw = sys.stdin.buffer.read(runtime.MAX_INPUT + 1)
            if len(raw) > runtime.MAX_INPUT:
                raise google.RouteOptimizationError('RUNTIME_PROTOCOL')
            result = handle(json.loads(raw))
        except google.RouteOptimizationError as exc:
            result = dict(protocol=runtime.PROTOCOL, ok=False, code=exc.code)
        except Exception:
            result = dict(protocol=runtime.PROTOCOL, ok=False, code='RUNTIME_PROTOCOL')
    output.write(json.dumps(result, separators=(',', ':'), allow_nan=False) + '\n')
    output.flush()


if __name__ == '__main__':
    main()
