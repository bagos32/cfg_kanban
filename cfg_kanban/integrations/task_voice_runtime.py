"""Small no-SDK bridge to the separate audio decoder process."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

HELPER = Path(__file__).with_name('task_voice_helper.py').resolve()
MAX_BYTES = 10*1024*1024


class VoiceError(ValueError):
    pass


def interpreter(conf):
    try:
        path = Path(conf.get('cfg_task_voice_python') or '')
        prefix = path.parent.parent.resolve()
        config = prefix/'pyvenv.cfg'
        if (not path.is_absolute() or path.parent.name != 'bin' or path.name not in ('python', 'python3')
                or not path.is_file() or not os.access(path, os.X_OK) or prefix == Path(sys.prefix).resolve()
                or config.stat().st_size > 8192 or 'include-system-site-packages = false' not in config.read_text().lower()
                or any(p.stat().st_mode & 0o022 for p in (prefix, path.parent, config, path.resolve()))):
            raise ValueError()
        return str(path)
    except (OSError, ValueError, TypeError):
        raise VoiceError('Configure cfg_task_voice_python to the separate voice venv/bin/python') from None


def exchange(conf, message):
    executable = interpreter(conf)
    process = None
    try:
        process = subprocess.Popen([executable, '-I', '-B', str(HELPER)], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True,
            cwd=str(HELPER.parent), env={'PATH':os.defpath, 'LANG':'C.UTF-8', 'TZ':'UTC'}, close_fds=True)
        output, _ = process.communicate(json.dumps(message).encode(), timeout=20)
        if len(output)>8192:
            raise VoiceError('VOICE_PROCESS')
        response = json.loads(output)
        if process.returncode or response.get('ok') is not True:
            raise VoiceError(response.get('code', 'INVALID_AUDIO'))
        if response.get('isolated') is not True or response.get('system_site_packages') is not False:
            raise VoiceError('VOICE_ISOLATION')
        return response
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        if isinstance(error, VoiceError):raise
        raise VoiceError('VOICE_PROCESS') from None
    finally:
        if process is not None:
            try:os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:pass
            process.communicate(timeout=5)


def inspect(conf):
    return exchange(conf, dict(operation='inspect'))


def decode(conf, source, output, mime, seconds, maximum_bytes):
    return exchange(conf, dict(operation='validate', source=str(source), output=str(output),
        mime=mime, seconds=seconds, maximum_bytes=maximum_bytes))
