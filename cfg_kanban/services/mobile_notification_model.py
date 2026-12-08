"""Pure task-assignment and Web Push input decisions; no ERP or network access."""
import base64
import hashlib
import json
import re
from urllib.parse import urlsplit

TERMINAL = frozenset(('Completed','Cancelled','Bypassed'))
NOTICE_ID = re.compile(r'^[a-f0-9]{32}$')
PUSH_HOSTS = frozenset(('fcm.googleapis.com','updates.push.services.mozilla.com','web.push.apple.com'))


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),default=str).encode()).hexdigest()


def published(task):
    return bool(task and task.get('status') not in TERMINAL | {'Ad Hoc Draft'} and
        (not task.get('adhoc_card') or task.get('adhoc_published_on')))


def assignment(task):
    return dict(company=task.get('company'),responsibility=task.get('responsible_role'),
        workstation=task.get('workstation'),owner=task.get('assigned_employee'),
        supervisor=task.get('assigned_supervisor'),
        helpers=sorted({r.get('employee') for r in task.get('adhoc_helpers') or [] if r.get('employee')}))


def recipients(task):
    value=assignment(task);result={}
    for role,people in (('Operator',[value['owner']]),('Helper',value['helpers']),('Supervisor',[value['supervisor']])):
        for employee in people:
            if employee:result.setdefault(employee,[]).append(role)
    return result


def assignment_change(before,task):
    if not published(task):return None
    current=assignment(task)
    if published(before):
        previous=assignment(before)
        if previous==current:return None
        # Taking a floating scheduled Task is already the employee's own action.
        if (not before.get('adhoc_card') and not previous['owner'] and current['owner']==task.get('started_by')
                and task.get('started_on') and not before.get('started_on')
                and dict(previous,owner=current['owner'])==current):return None
        kind='Reassignment'
    else:kind='New Assignment'
    return dict(kind=kind,assignment_hash=digest(current),recipients=recipients(task))


def decode_key(value,length):
    if not isinstance(value,str) or len(value)>200 or not re.fullmatch(r'[A-Za-z0-9_-]+={0,2}',value):raise ValueError('INVALID_SUBSCRIPTION')
    try:data=base64.b64decode(value.rstrip('=')+'='*((-len(value.rstrip('=')))%4),altchars=b'-_',validate=True)
    except (ValueError,TypeError):raise ValueError('INVALID_SUBSCRIPTION') from None
    if len(data)!=length:raise ValueError('INVALID_SUBSCRIPTION')
    return data


def subscription(value):
    if not isinstance(value,dict) or set(value)-{'endpoint','keys','expirationTime'}:raise ValueError('INVALID_SUBSCRIPTION')
    endpoint=value.get('endpoint')
    if not isinstance(endpoint,str) or not 1<len(endpoint)<=4096:raise ValueError('INVALID_SUBSCRIPTION')
    try:
        parsed=urlsplit(endpoint);host=parsed.hostname or ''
        if (parsed.scheme!='https' or parsed.username or parsed.password or parsed.fragment or parsed.port not in (None,443)
                or not parsed.path or not (host in PUSH_HOSTS or host.endswith('.push.apple.com'))
                or parsed.netloc not in (host,host+':443')):raise ValueError()
    except ValueError:raise ValueError('UNSUPPORTED_PUSH_SERVICE') from None
    keys=value.get('keys')
    if not isinstance(keys,dict) or set(keys)!={'p256dh','auth'}:raise ValueError('INVALID_SUBSCRIPTION')
    public=decode_key(keys['p256dh'],65);decode_key(keys['auth'],16)
    if public[0]!=4:raise ValueError('INVALID_SUBSCRIPTION')
    return dict(endpoint=endpoint,keys={k:keys[k].rstrip('=') for k in ('p256dh','auth')})


def push_payload(notice_id):
    if not isinstance(notice_id,str) or not NOTICE_ID.fullmatch(notice_id):raise ValueError('INVALID_NOTICE')
    # Business names, Task IDs, Company, employee, instructions and URLs stay off
    # the lock screen and out of the third-party push service payload.
    return dict(version=1,kind='cfg_task_assignment',notice_id=notice_id)
