"""Web Push runs in its own venv; no sender SDK enters the Bench interpreter."""
import json
import os
from pathlib import Path
import re
import signal
import subprocess
from cfg_kanban.services.mobile_notification_model import decode_key

HELPER=Path(__file__).with_name('mobile_push_helper.py').resolve()


class PushError(ValueError):
    pass


def configuration(conf):
    from cfg_kanban.integrations.task_voice_runtime import interpreter, VoiceError
    try:
        python=interpreter({'cfg_task_voice_python':conf.get('cfg_mobile_push_python')})
        key=Path(conf.get('cfg_mobile_push_private_key') or '')
        public=conf.get('cfg_mobile_push_public_key')
        contact=conf.get('cfg_mobile_push_contact')
        if (not key.is_absolute() or key.is_symlink() or not key.is_file() or key.stat().st_size>8192
                or key.stat().st_uid!=os.getuid() or key.stat().st_mode&0o077
                or key.parent.stat().st_mode&0o022 or decode_key(public,65)[0]!=4
                or not isinstance(contact,str) or len(contact)>300
                or not re.fullmatch(r'mailto:[^\s/@]+@[^\s/@:]+\.[^\s/@:]+',contact)):
            raise ValueError()
        return dict(python=python,key_path=str(key),public_key=public,contact=contact)
    except (OSError,TypeError,ValueError,VoiceError):
        raise PushError('PUSH_CONFIGURATION') from None


def exchange(conf,message):
    cfg=configuration(conf);process=None
    try:
        body=json.dumps(dict(message,key_path=cfg['key_path'],public_key=cfg['public_key'],contact=cfg['contact'])).encode()
        if len(body)>16384:raise PushError('INVALID_PUSH_INPUT')
        process=subprocess.Popen([cfg['python'],'-I','-B',str(HELPER)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,cwd=str(HELPER.parent),env={'PATH':os.defpath,'LANG':'C.UTF-8'},
            start_new_session=True,close_fds=True)
        output,_=process.communicate(body,timeout=15)
        if len(output)>8192:raise ValueError()
        result=json.loads(output)
        if (process.returncode or result.get('ok')is not True or result.get('isolated')is not True
                or result.get('system_site_packages')is not False):
            raise PushError('PUSH_PROCESS')
        return result
    except (OSError,ValueError,subprocess.TimeoutExpired) as error:
        if isinstance(error,PushError):raise
        raise PushError('PUSH_PROCESS') from None
    finally:
        if process is not None:
            try:os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            process.communicate(timeout=5)


def inspect(conf):return exchange(conf,dict(operation='inspect'))


def validate_subscription(conf,value):return exchange(conf,dict(operation='validate_subscription',subscription=value))


def send(conf,value,notice_id):return exchange(conf,dict(operation='send',subscription=value,notice_id=notice_id))
