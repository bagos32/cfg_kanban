"""Stdlib-only bridge to an isolated Google SDK process; never import that SDK in Bench.

Validation, no-network inspection and a transient preview are supported. Preview results
must never enter a persisted job result. No Trip acceptance operation exists here.
"""
import hashlib
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import time

from cfg_kanban.integrations import google_route_optimizer as google
from cfg_kanban.integrations import google_journey_eta as eta
from cfg_kanban.services import route_planner_model as model

PROTOCOL = 1
GOOGLE_AUTH_VERSION = '2.63.1'
REQUESTS_VERSION = '2.34.2'
MAX_INPUT = 65536
MAX_OUTPUT = 262144
PROCESS_SECONDS = 75
HELPER = Path(__file__).with_name('google_route_helper.py').resolve()
REQUIREMENTS = Path(__file__).with_name('google_route_requirements.txt').resolve()
RUNTIME_FIELDS = {'python_executable', 'python_prefix', 'google_auth_version', 'requests_version',
    'helper_process_id', 'isolated', 'system_site_packages'}


def _python(value):
    """Keep the venv interpreter symlink; resolving it would launch the base Python."""
    try:
        path = Path(value or '')
        if not path.is_absolute() or path.name not in ('python', 'python3') or path.parent.name != 'bin':
            raise ValueError()
        path = path.parent.resolve() / path.name
        prefix = path.parent.parent
        config = prefix / 'pyvenv.cfg'
        if (not path.is_file() or not os.access(path, os.X_OK)
                or prefix == Path(sys.prefix).resolve() or config.stat().st_size > 8192
                or any(p.stat().st_mode & 0o022 for p in (prefix, path.parent, config, path.resolve()))):
            raise ValueError()
        settings = {k.strip().lower(): v.strip().lower() for k, v in (
            line.split('=', 1) for line in config.read_text().splitlines() if '=' in line)}
        if settings.get('include-system-site-packages') != 'false':
            raise ValueError()
        return str(path), config.read_bytes()
    except (OSError, ValueError, TypeError):
        raise google.RouteOptimizationError('RUNTIME_CONFIGURATION') from None


def read_configuration(conf):
    approved = google.read_configuration(conf)
    executable, venv_config = _python(conf.get('cfg_google_route_python'))
    # Fence a queued check against connection, interpreter and application-code changes.
    sources = [Path(__file__).resolve(), HELPER, Path(google.__file__).resolve(),
        Path(model.__file__).resolve(), Path(google.road.__file__).resolve(), Path(eta.__file__).resolve(),
        Path(__file__).resolve().parents[1] / 'services' / 'journey_monitoring.py',
        Path(__file__).with_name('journey_policy.py').resolve(), REQUIREMENTS]
    try:
        identity = dict(credentials=approved['fingerprint'], python=executable,
            venv=hashlib.sha256(venv_config).hexdigest(),
            code=[hashlib.sha256(path.read_bytes()).hexdigest() for path in sources])
    except OSError:
        raise google.RouteOptimizationError('RUNTIME_CONFIGURATION') from None
    return dict(project=approved['project'], service_account=approved['service_account'],
        credentials_file=str(conf['cfg_google_route_credentials_file']),
        credential_fingerprint=approved['fingerprint'], python=executable,
        fingerprint=hashlib.sha256(model.encode(identity).encode()).hexdigest())


def _environment(executable):
    # Do not inherit Bench PYTHONPATH, ADC, AWS credentials/profile/region, proxies,
    # netrc/home, LD_PRELOAD or SDK endpoint overrides. No parent environment mutation.
    return {'PATH': str(Path(executable).parent) + os.pathsep + os.defpath,
        'LANG': 'C.UTF-8', 'TZ': 'UTC'}


def _stop(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait(timeout=5)


def _exchange(executable, message):
    """Bound both pipe directions and wall time, discard stderr, kill/reap on every exit."""
    raw = model.encode(message).encode()
    if len(raw) > MAX_INPUT:
        raise google.RouteOptimizationError('RUNTIME_PROTOCOL')
    process = None
    try:
        process = subprocess.Popen([executable, '-I', '-B', str(HELPER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            cwd=str(Path(executable).parent.parent), env=_environment(executable),
            start_new_session=True, close_fds=True, bufsize=0)
        deadline = time.monotonic() + PROCESS_SECONDS
        output, offset = bytearray(), 0
        with selectors.DefaultSelector() as selector:
            for stream, event in ((process.stdin, selectors.EVENT_WRITE), (process.stdout, selectors.EVENT_READ)):
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, event)
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise google.RouteOptimizationError('RUNTIME_TIMEOUT')
                for key, event in selector.select(remaining):
                    stream = key.fileobj
                    if event & selectors.EVENT_WRITE:
                        try:
                            offset += os.write(stream.fileno(), raw[offset:offset + 16384])
                        except BrokenPipeError:
                            offset = len(raw)
                        if offset == len(raw):
                            selector.unregister(stream)
                            stream.close()
                    else:
                        part = os.read(stream.fileno(), min(16384, MAX_OUTPUT + 1 - len(output)))
                        if not part:
                            selector.unregister(stream)
                            stream.close()
                        else:
                            output.extend(part)
                            if len(output) > MAX_OUTPUT:
                                raise google.RouteOptimizationError('RUNTIME_PROTOCOL')
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise google.RouteOptimizationError('RUNTIME_TIMEOUT')
            if process.wait(timeout=remaining) != 0:
                raise google.RouteOptimizationError('RUNTIME_PROCESS')
        return json.loads(output)
    except google.RouteOptimizationError:
        raise
    except subprocess.TimeoutExpired:
        raise google.RouteOptimizationError('RUNTIME_TIMEOUT') from None
    except (ValueError, UnicodeError):
        raise google.RouteOptimizationError('RUNTIME_PROTOCOL') from None
    except OSError:
        raise google.RouteOptimizationError('RUNTIME_PROCESS') from None
    finally:
        if process is not None:
            _stop(process)
            for stream in (process.stdin, process.stdout):
                if not stream.closed:
                    stream.close()


def _result(configuration, operation, message):
    response = _exchange(configuration['python'], message)
    if not isinstance(response, dict) or type(response.get('protocol')) is not int or response['protocol'] != PROTOCOL:
        raise google.RouteOptimizationError('RUNTIME_PROTOCOL')
    if response.get('ok') is False and set(response) == {'protocol', 'ok', 'code'}:
        code = response['code']
        raise google.RouteOptimizationError(code if isinstance(code, str) and code in google.MESSAGES else 'RUNTIME_PROTOCOL')
    required = {'protocol', 'ok', 'operation', 'runtime'}
    if operation in ('validate', 'preview', 'eta'):
        required |= {'validated', 'imdsv2_verified'} if operation == 'validate' else ({'estimate', 'imdsv2_verified'} if operation == 'eta' else {'proposal', 'imdsv2_verified'})
    if (set(response) != required or response.get('ok') is not True
            or response.get('operation') != operation
            or (operation == 'validate' and (response['validated'] is not True or response['imdsv2_verified'] is not True))):
        raise google.RouteOptimizationError('RUNTIME_PROTOCOL')
    runtime = response['runtime']
    prefix = str(Path(configuration['python']).parent.parent)
    if (not isinstance(runtime, dict) or set(runtime) != RUNTIME_FIELDS
            or runtime.get('python_executable') != configuration['python'] or runtime.get('python_prefix') != prefix
            or runtime.get('google_auth_version') != GOOGLE_AUTH_VERSION or runtime.get('requests_version') != REQUESTS_VERSION
            or type(runtime.get('helper_process_id')) is not int or runtime['helper_process_id'] <= 0
            or runtime.get('isolated') is not True or runtime.get('system_site_packages') is not False):
        raise google.RouteOptimizationError('RUNTIME_PROTOCOL')
    if operation == 'eta':
        if response['imdsv2_verified'] is not True:
            raise google.RouteOptimizationError('RUNTIME_PROTOCOL')
        try:
            eta.validate_result(message['model'], response['estimate'])
        except (ValueError, TypeError, KeyError):
            raise google.RouteOptimizationError('RESPONSE') from None
        return dict(runtime, imdsv2_verified=True, estimate=response['estimate'])
    if operation == 'preview':
        if response['imdsv2_verified'] is not True:
            raise google.RouteOptimizationError('RUNTIME_PROTOCOL')
        try:
            google.validate_proposal(message['model'], response['proposal'])
        except (ValueError, TypeError, KeyError):
            raise google.RouteOptimizationError('RESPONSE') from None
        return dict(runtime, imdsv2_verified=True, proposal=response['proposal'])
    return dict(runtime, **({'imdsv2_verified': True, 'credential_source': 'AWS IMDSv2'} if operation == 'validate' else {}))


def inspect_runtime(configuration):
    """No credentials or model are sent and no network calls are permitted by this operation."""
    return _result(configuration, 'inspect', dict(protocol=PROTOCOL, operation='inspect'))


def validate(configuration, payload):
    google.build_request(payload, 'VALIDATE_ONLY')  # Reject extra/PII fields before starting a process.
    message = dict(protocol=PROTOCOL, operation='validate', project=configuration['project'],
        credentials_file=configuration['credentials_file'],
        credential_fingerprint=configuration['credential_fingerprint'], model=payload)
    return _result(configuration, 'validate', message)


def preview(configuration, payload):
    """One bounded paid solve; returned content is for immediate display only, never a cache."""
    google.build_request(payload, 'DEFAULT_SOLVE')
    message = dict(protocol=PROTOCOL, operation='preview', project=configuration['project'],
        credentials_file=configuration['credentials_file'],
        credential_fingerprint=configuration['credential_fingerprint'], model=payload)
    return _result(configuration, 'preview', message)


def journey_eta(configuration, payload):
    """One paid fixed-order traffic estimate; caller enforces a bounded transient TTL."""
    eta.build_request(payload)
    return _result(configuration, 'eta', dict(protocol=PROTOCOL, operation='eta',
        project=configuration['project'], credentials_file=configuration['credentials_file'],
        credential_fingerprint=configuration['credential_fingerprint'], model=payload))
