"""Passkey verification uses a separate environment; Bench dependencies stay pinned."""
import json
import os
from pathlib import Path
import signal
import subprocess


def verify(conf,message):
    from cfg_kanban.integrations.task_voice_runtime import interpreter, VoiceError
    try:python=interpreter({'cfg_task_voice_python':conf.get('cfg_mobile_auth_python')})
    except VoiceError:raise ValueError('Configure cfg_mobile_auth_python to the separate passkey venv/bin/python') from None
    helper=Path(__file__).with_name('mobile_passkey_helper.py').resolve()
    process=None
    try:
        payload=json.dumps(message).encode()
        if len(payload)>131072:raise ValueError('Passkey response is too large')
        process=subprocess.Popen([python,'-I','-B',str(helper)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            cwd=str(helper.parent),env={'PATH':os.defpath,'LANG':'C.UTF-8'},start_new_session=True,close_fds=True)
        output,_=process.communicate(payload,timeout=15)
        if len(output)>16384:raise ValueError()
        reply=json.loads(output)
        if process.returncode or reply.get('ok') is not True or reply.get('isolated') is not True or reply.get('system_site_packages') is not False:raise ValueError()
        return reply
    except (ValueError,OSError,subprocess.TimeoutExpired):raise ValueError('Passkey could not be verified. Start confirmation again; authorised re-pairing remains available.') from None
    finally:
        if process is not None:
            try:os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            process.communicate(timeout=5)
