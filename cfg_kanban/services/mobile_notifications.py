"""Opt-in task assignment alerts. No Task action or stock posting runs here.

Task commit -> durable assignment event -> device notice -> isolated Web Push.
Push acceptance, opening a notice and completing a Task are distinct facts.
"""
import datetime as dt
import json
import secrets

import frappe
from frappe.utils import cint,get_datetime,now_datetime
from cfg_kanban.services import mobile_identity as identity
from cfg_kanban.services import mobile_notification_model as model
from cfg_kanban.integrations import mobile_push_runtime as runtime

TASK='CFG Kanban Task'
EVENT='CFG Kanban Mobile Task Event'
NOTICE='CFG Kanban Mobile Task Notice'


def _private_worker():
    if getattr(frappe.local,'request',None)is not None:identity.deny('Notification dispatch is private worker work')


def _enabled(settings):return bool(settings.enabled and settings.allow_tasks and cint(settings.get('allow_task_notifications')))


def _insert(doctype,field,key,values):
    existing=frappe.db.get_value(doctype,{field:key},'name')
    if existing:return frappe.get_doc(doctype,existing)
    try:return identity.new(doctype,**dict(values,**{field:key}))
    except frappe.UniqueValidationError:
        existing=frappe.db.get_value(doctype,{field:key},'name',for_update=True)
        if not existing:raise
        return frappe.get_doc(doctype,existing)


def capture_task(doc,method=None):
    """Capture only assignment changes, in the Task transaction; never send here."""
    marker='cfg_notice_'+secrets.token_hex(8);saved=False;started=False
    try:
        if not frappe.db.get_single_value(identity.SETTINGS,'allow_task_notifications'):return
        change=model.assignment_change(doc.get_doc_before_save(),doc)
        if not change or not change['recipients']:return
        frappe.db.savepoint(marker);started=True
        settings=frappe.get_single(identity.SETTINGS)
        if not _enabled(settings):return
        key=model.digest([doc.name,str(doc.modified),change['assignment_hash'],change['kind']])
        event=_insert(EVENT,'event_key',key,dict(task=doc.name,company=doc.company,kind=change['kind'],
            task_modified=doc.modified,assignment_hash=change['assignment_hash'],
            recipients_json=json.dumps(change['recipients'],sort_keys=True),state='Pending',
            expires_on=now_datetime()+dt.timedelta(minutes=cint(settings.get('task_notification_expiry_minutes')) or 60)))
        saved=True
        # Catch failures in the AFTER-commit callback itself, so a Redis outage
        # cannot turn a committed Task publication into a misleading HTTP error.
        frappe.db.after_commit.add(lambda name=event.name:_queue_event(name))
    except Exception:
        # No network here. Keep a durable pending event if only queueing failed;
        # isolate a failed capture from the Task's valid business transaction.
        if started and not saved:frappe.db.rollback(save_point=marker)
        try:frappe.log_error('Task assignment alert capture/queue needs review.','Mobile Task Notifications')
        except Exception:pass


def _queue_event(event_name):
    # A surrounding business savepoint may have rolled the event back.
    try:
        if frappe.db.get_value(EVENT,event_name,'state')!='Pending':return
        frappe.enqueue('cfg_kanban.services.mobile_notifications.expand_event',queue='long',event_name=event_name)
    except Exception:
        # The committed Pending event is recovered by the minute scheduler.
        try:frappe.log_error('Task notification queue unavailable; pending event retained.','Mobile Task Notifications')
        except Exception:pass


def _actor(device,settings):
    if (not _enabled(settings) or device.state!='Active' or not device.expires_on
            or get_datetime(device.expires_on)<=now_datetime() or not cint(device.get('task_notifications_allowed'))
            or not cint(device.get('task_notifications_enabled')) or not device.get('push_subscription')):
        return None
    identity._terminal(settings)
    profile,employee=identity._profile(device.operator_profile,device.employee)
    if not cint(profile.get('mobile_task_notifications')):return None
    return dict(device=device,profile=profile,employee=employee,settings=settings,
        session=frappe._dict(terminal_user=settings.terminal_user))


def _task_access(actor,task):
    if not model.published(task) or actor['profile'].employee not in model.recipients(task):return False
    from cfg_kanban.services.mobile_operations import private,_task
    with private(actor):
        identity.company_scope(actor['profile'],identity._companies(actor['device']))
        _task(actor,task.name,detail=True,document=task)
    return True


def _current(event,task):
    latest=frappe.db.get_value(EVENT,{'task':task.name},'name',order_by='task_modified desc, creation desc')
    return latest==event.name and event.assignment_hash==model.digest(model.assignment(task)) and model.published(task)


def expand_event(event_name):
    _private_worker();event=frappe.get_doc(EVENT,event_name,for_update=True)
    if event.state!='Pending':return
    settings=frappe.get_single(identity.SETTINGS)
    try:task=frappe.get_doc(TASK,event.task)
    except frappe.DoesNotExistError:
        event.state='Expanded';identity.save(event);frappe.db.commit();return
    if _enabled(settings) and get_datetime(event.expires_on)>now_datetime() and _current(event,task):
        employees=set(frappe.parse_json(event.recipients_json)or{})
        offset=0
        while True:
            devices=frappe.get_all(identity.DEVICE,filters={'employee':['in',sorted(employees)],'state':'Active',
                'task_notifications_allowed':1,'task_notifications_enabled':1},fields=['name'],
                order_by='name asc',limit_start=offset,limit_page_length=200)
            for candidate in devices:
                device=frappe.get_doc(identity.DEVICE,candidate.name)
                try:
                    actor=_actor(device,settings)
                    if not actor or not _task_access(actor,task):continue
                except (frappe.PermissionError,frappe.DoesNotExistError):continue
                notice=_insert(NOTICE,'notice_key',model.digest([event.name,device.name,device.employee]),
                    dict(assignment_event=event.name,task=task.name,company=task.company,device=device.name,
                        employee=device.employee,operator_profile=device.operator_profile,kind=event.kind,
                        assignment_roles=', '.join(model.recipients(task)[device.employee]),
                        notice_id=secrets.token_hex(16),subscription_generation=device.push_generation,
                        state='Queued',attempts=0,next_attempt_on=now_datetime(),expires_on=event.expires_on))
                frappe.enqueue('cfg_kanban.services.mobile_notifications.deliver',queue='long',
                    enqueue_after_commit=True,notice_name=notice.name)
            if len(devices)<200:break
            offset+=len(devices)
    event.state='Expanded';identity.save(event)
    frappe.db.commit()


def _eligible(device,notice,settings):
    actor=_actor(device,settings)
    if (not actor or notice.employee!=device.employee or notice.operator_profile!=device.operator_profile
            or notice.subscription_generation!=device.push_generation
            or notice.company not in identity._companies(device) or get_datetime(notice.expires_on)<=now_datetime()):return None
    task=frappe.get_doc(TASK,notice.task);event=frappe.get_doc(EVENT,notice.assignment_event)
    if not _current(event,task) or not _task_access(actor,task):return None
    return actor


def _finish(notice,state,code):
    notice.state=state;notice.last_code=code;identity.save(notice)


def _clear_subscription(device,state):
    device.update(dict(task_notifications_enabled=0,push_subscription=None,push_endpoint_hash=None,
        push_generation=secrets.token_hex(16),push_key_id=None,push_last_state=state))
    identity.save(device)


def deliver(notice_name):
    _private_worker()
    # Device -> Notice matches mobile preference/open/revoke lock order.
    peek=frappe.get_doc(NOTICE,notice_name)
    device=frappe.get_doc(identity.DEVICE,peek.device,for_update=True)
    notice=frappe.get_doc(NOTICE,notice_name,for_update=True)
    if notice.state not in ('Queued','Retryable'):return
    if notice.next_attempt_on and get_datetime(notice.next_attempt_on)>now_datetime():return
    settings=frappe.get_single(identity.SETTINGS)
    try:actor=_eligible(device,notice,settings)
    except (frappe.PermissionError,frappe.DoesNotExistError):actor=None
    if not actor:
        _finish(notice,'Suppressed','ACCESS_OR_ASSIGNMENT_CHANGED');return
    notice.state='Sending';notice.attempts=cint(notice.attempts)+1;notice.sending_on=now_datetime();identity.save(notice)
    # A crashed/uncertain send never automatically replays. Explicit provider
    # rejections (429/503) are bounded retries under the SAME notice ID/topic.
    frappe.db.commit()
    device=frappe.get_doc(identity.DEVICE,peek.device,for_update=True)
    notice=frappe.get_doc(NOTICE,notice_name,for_update=True)
    if notice.state!='Sending':return
    try:
        settings=frappe.get_single(identity.SETTINGS);actor=_eligible(device,notice,settings)
        if not actor:
            _finish(notice,'Suppressed','ACCESS_OR_ASSIGNMENT_CHANGED');return
        config=runtime.configuration(frappe.conf)
        if device.push_key_id!=model.digest(config['public_key']):
            _clear_subscription(device,'Key changed; enable notifications again')
            _finish(notice,'Suppressed','PUSH_KEY_CHANGED');return
        from frappe.utils.password import decrypt
        value=model.subscription(frappe.parse_json(decrypt(device.push_subscription)))
        result=runtime.send(frappe.conf,value,notice.notice_id)
    except (frappe.PermissionError,frappe.DoesNotExistError):
        _finish(notice,'Suppressed','ACCESS_OR_ASSIGNMENT_CHANGED');return
    except runtime.PushError as error:
        result=dict(outcome='Retryable',code='PUSH_CONFIGURATION') if str(error)=='PUSH_CONFIGURATION' else dict(outcome='Unknown',code='PUSH_OUTCOME_UNKNOWN')
    except Exception:result=dict(outcome='Unknown',code='PUSH_OUTCOME_UNKNOWN')
    outcome=result.get('outcome')
    if outcome=='Accepted':
        notice.accepted_on=now_datetime();_finish(notice,'Accepted','PUSH_ACCEPTED')
    elif outcome=='Gone':
        _clear_subscription(device,'Subscription expired; enable notifications again')
        _finish(notice,'Failed','SUBSCRIPTION_EXPIRED')
    elif outcome=='Retryable' and notice.attempts<3 and get_datetime(notice.expires_on)>now_datetime():
        notice.next_attempt_on=now_datetime()+dt.timedelta(seconds=60*2**(notice.attempts-1))
        _finish(notice,'Retryable','PUSH_BUSY' if result.get('code')=='PUSH_BUSY' else 'PUSH_CONFIGURATION')
    else:_finish(notice,'Unknown' if outcome=='Unknown' else 'Failed','PUSH_OUTCOME_UNKNOWN' if outcome=='Unknown' else 'PUSH_REJECTED')
    frappe.db.commit()


def dispatch_due():
    _private_worker()
    if frappe.db.get_single_value(identity.SETTINGS,'allow_task_notifications'):
        for event in frappe.get_all(EVENT,filters={'state':'Pending'},fields=['name'],order_by='creation asc',limit_page_length=50):
            frappe.enqueue('cfg_kanban.services.mobile_notifications.expand_event',queue='long',event_name=event.name)
        for notice in frappe.get_all(NOTICE,filters={'state':['in',['Queued','Retryable']],
                'next_attempt_on':['<=',now_datetime()]},fields=['name'],order_by='creation asc',limit_page_length=100):
            frappe.enqueue('cfg_kanban.services.mobile_notifications.deliver',queue='long',notice_name=notice.name)
    _expire_sending()


def _expire_sending():
    # No retransmission after a worker disappeared during a network send.
    for row in frappe.get_all(NOTICE,filters={'state':'Sending','sending_on':['<',now_datetime()-dt.timedelta(minutes=2)]},fields=['name'],limit_page_length=100):
        peek=frappe.get_doc(NOTICE,row.name);frappe.get_doc(identity.DEVICE,peek.device,for_update=True)
        notice=frappe.get_doc(NOTICE,row.name,for_update=True)
        if notice.state=='Sending' and get_datetime(notice.sending_on)<now_datetime()-dt.timedelta(minutes=2):
            _finish(notice,'Unknown','PUSH_OUTCOME_UNKNOWN')


def _configuration_public():
    config=runtime.configuration(frappe.conf)
    return dict(public_key=config['public_key'],key_id=model.digest(config['public_key']))


def _permission(actor):
    device=actor['device'];profile=actor['profile'];settings=actor['settings']
    if not _enabled(settings):return 'Task notifications are not enabled on this site'
    if not cint(profile.get('mobile_task_notifications')):return 'Task notifications are not allowed for this Employee'
    if not cint(device.get('task_notifications_allowed')):return 'Task notifications are paused by the administrator on this device'
    from cfg_kanban.services.mobile_access import grant
    if not any(grant(profile,c,'My Tasks') for c in identity._companies(device)):return 'My Tasks is not enabled for this paired device Company'
    return None


@frappe.whitelist(allow_guest=True,methods=['POST'])
def preferences():
    actor=identity.authenticate();reason=_permission(actor);device=actor['device'];config={}
    if not reason:
        try:config=_configuration_public()
        except runtime.PushError:reason='Task notification server setup is incomplete'
    return dict(allowed=not reason,reason=reason,enabled=bool(device.get('task_notifications_enabled')),
        state=device.get('push_last_state')or'Not enabled',registered_on=device.get('push_registered_on'),
        key_changed=bool(config and device.get('push_key_id') and device.push_key_id!=config['key_id']),**config)


@frappe.whitelist(allow_guest=True,methods=['POST'])
def enable(subscription):
    actor=identity.authenticate(touch=True);reason=_permission(actor)
    if reason:identity.deny(reason)
    from cfg_kanban.services.network_display import _rate
    _rate('mobile-push-setup',actor['device'].name,10,600)
    try:
        value=model.subscription(frappe.parse_json(subscription));config=_configuration_public()
        runtime.validate_subscription(frappe.conf,value)
    except (ValueError,runtime.PushError):frappe.throw('Push subscription or server setup could not be validated. Keep using My Tasks and retry notification setup.')
    device=actor['device'];endpoint=model.digest(value['endpoint'])
    other=frappe.db.get_value(identity.DEVICE,{'push_endpoint_hash':endpoint},'name',for_update=True)
    if other and other!=device.name:
        previous=frappe.get_doc(identity.DEVICE,other,for_update=True)
        if previous.state!='Revoked' and previous.expires_on and get_datetime(previous.expires_on)>now_datetime():
            identity.deny('This browser subscription is already paired to another active device. Ask the office to review the old pairing.')
        _clear_subscription(previous,'Replaced after revocation or expiry')
    from frappe.utils.password import encrypt,decrypt
    same=bool(device.push_subscription and device.push_key_id==config['key_id'] and
        frappe.parse_json(decrypt(device.push_subscription))==value)
    device.update(dict(task_notifications_enabled=1,push_endpoint_hash=endpoint,
        push_subscription=encrypt(frappe.as_json(value)),push_key_id=config['key_id'],
        push_generation=device.push_generation if same and device.push_generation else secrets.token_hex(16),
        push_registered_on=now_datetime(),push_last_state='Enabled'))
    try:identity.save(device)
    except frappe.UniqueValidationError:frappe.throw('This browser subscription changed during setup. Ask the office to review its pairing, then enable alerts again.')
    return dict(enabled=True,state='Enabled')


@frappe.whitelist(allow_guest=True,methods=['POST'])
def disable():
    actor=identity.authenticate(touch=True);_clear_subscription(actor['device'],'Disabled by employee')
    return dict(enabled=False,state='Disabled')


def notice_reference(actor,notice_id,opened=False):
    """Exact paired identity + current Task access; metadata only, no Task action."""
    device=actor['device']
    if not isinstance(notice_id,str) or not model.NOTICE_ID.fullmatch(notice_id):identity.deny('This task notification is unavailable')
    name=frappe.db.get_value(NOTICE,{'notice_id':notice_id,'device':device.name,'employee':actor['profile'].employee},'name')
    if not name:identity.deny('This task notification belongs to another paired identity or has expired')
    notice=frappe.get_doc(NOTICE,name,for_update=opened)
    # authorize() also runs in Guest HTTP requests. Use the same pure scope read
    # as other mobile Task operations there; never enter private() in HTTP.
    if getattr(frappe.local,'request',None)is not None:
        from cfg_kanban.services.mobile_operations import _task
        if (_permission(actor) or notice.subscription_generation!=device.push_generation
                or get_datetime(notice.expires_on)<=now_datetime()):identity.deny('Notification access changed; open My Tasks')
        task=frappe.get_doc(TASK,notice.task);event=frappe.get_doc(EVENT,notice.assignment_event)
        if not _current(event,task) or device.employee not in model.recipients(task):identity.deny('This assignment changed; open My Tasks')
        _task(actor,task.name,detail=True,document=task)
    else:
        try:allowed=_eligible(device,notice,actor['settings'])
        except (frappe.PermissionError,frappe.DoesNotExistError):allowed=None
        if not allowed:identity.deny('This assignment or notification access changed. Open My Tasks for your current work.')
    if opened and not notice.opened_on:notice.opened_on=now_datetime();identity.save(notice)
    return dict(task=notice.task,company=notice.company,kind=notice.kind)


@frappe.whitelist(methods=['POST'])
def set_device_allowed(device,allowed):
    frappe.only_for('System Manager');row=frappe.get_doc(identity.DEVICE,device,for_update=True)
    identity._manager(identity._companies(row))
    if str(allowed)not in ('0','1'):frappe.throw('Choose Allow or Pause for this device')
    row.task_notifications_allowed=cint(allowed)
    if not row.task_notifications_allowed:_clear_subscription(row,'Paused by administrator')
    else:identity.save(row)
    return dict(allowed=bool(row.task_notifications_allowed),enabled=bool(row.task_notifications_enabled))


@frappe.whitelist(methods=['POST'])
def inspect_runtime():
    frappe.only_for('System Manager')
    try:return dict(push_requests=0,**runtime.inspect(frappe.conf))
    except runtime.PushError:frappe.throw('Configure the separate cfg_mobile_push_python, private VAPID key, public key and contact; see the Mobile Task Notifications setup guide.')
