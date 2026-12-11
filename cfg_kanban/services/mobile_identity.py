"""Personal mobile credentials: one-use office invitations, HttpOnly cookies and UV passkeys.

No Desk login, badge redemption, reusable browser token or HTTP user elevation.
Only the private fixed-operation worker consumes ACTOR.
"""
import contextlib
import contextvars
import datetime as dt
import hashlib
import hmac
import json
import secrets
from urllib.parse import urlsplit

import frappe
from frappe.utils import cint, get_datetime, now_datetime

DEVICE='CFG Kanban Mobile Device'
INVITE='CFG Kanban Mobile Invitation'
JOB='CFG Kanban Mobile Operation'
SETTINGS='CFG Kanban Mobile Settings'
DEVICE_COOKIE='__Host-cfg_mobile_device'
SESSION_COOKIE='__Host-cfg_mobile_session'
PENDING_COOKIE='__Host-cfg_mobile_challenge'
PANELS=('My Tasks','Logistics','Driver Route','Receive Stock')
ACTOR=contextvars.ContextVar('cfg_mobile_actor',default=None)
WRITING=contextvars.ContextVar('cfg_mobile_record_write',default=False)


def deny(message='Pair this phone with an authorised administrator'):
    frappe.throw(message,frappe.PermissionError)


def digest(value):return hashlib.sha256(str(value or '').encode()).hexdigest()


def settings():
    s=frappe.get_single(SETTINGS)
    if not s.enabled:deny('CFG Kanban Mobile is not enabled on this site')
    return s


def _terminal(s):
    user=frappe.get_doc('User',s.terminal_user)
    roles=set(frappe.get_roles(user.name))
    if not user.enabled or user.user_type!='System User' or user.name in ('Administrator','Guest') or 'Kanban Terminal'not in roles or roles-{'All','Guest','Desk User','Kanban Terminal'}:
        deny('The non-interactive mobile terminal identity is no longer available')
    return user


def validate_settings(doc):
    frappe.only_for('System Manager')
    for name,low,high in [('session_minutes',5,60),('absolute_session_hours',1,24),('device_days',1,180),('invitation_minutes',1,15)]:
        value=doc.get(name)
        try:number=float(value)
        except (TypeError,ValueError):number=0
        if not number.is_integer() or not low<=number<=high:frappe.throw(name+' is outside its supported limit')
    for name,low,high,default in [('task_notification_expiry_minutes',5,1440,60)]:
        value=doc.get(name)
        if value in (None,''):value=default
        try:number=float(value)
        except (TypeError,ValueError):number=0
        if not number.is_integer() or not low<=number<=high:frappe.throw(name+' is outside its supported limit')
    if doc.get('allow_task_notifications') and not doc.allow_tasks:frappe.throw('Enable My Tasks before task notifications')
    if not doc.enabled:return
    user=frappe.get_doc('User',doc.terminal_user)
    roles=set(frappe.get_roles(user.name))
    if (not user.enabled or user.user_type!='System User' or user.name in ('Administrator','Guest',frappe.session.user)
        or 'Kanban Terminal' not in roles or roles-{'All','Guest','Desk User','Kanban Terminal'}):
        deny('Use a separate non-interactive User with only the Kanban Terminal role; business rights stay in the Company bridge')


def guard_record(doc):
    if doc.doctype==SETTINGS:return validate_settings(doc)
    if not WRITING.get():deny('Mobile credentials and receipts are controlled; use Pair Mobile Device')


@contextlib.contextmanager
def writing():
    mark=WRITING.set(True)
    try:yield
    finally:WRITING.reset(mark)


def save(doc):
    with writing():return doc.insert(ignore_permissions=True) if doc.is_new() else doc.save(ignore_permissions=True)


def new(doctype,**values):return save(frappe.get_doc(dict(doctype=doctype,**values)))


def origin():
    parsed=urlsplit(frappe.utils.get_url())
    if parsed.scheme!='https' or parsed.username or parsed.password:deny('Mobile requires the configured HTTPS site URL')
    return 'https://'+parsed.netloc


def request():
    s=settings();r=frappe.local.request
    if (r.method!='POST' or r.headers.get('Origin')!=origin() or r.headers.get('Sec-Fetch-Site')=='cross-site'
        or r.headers.get('X-CFG-Mobile')!='1'):
        deny('Open Mobile from its own HTTPS site')
    from cfg_kanban.services.network_display import _rate
    _rate('mobile-request',r.remote_addr,600,60)
    return s


def cookie(name,value,seconds):
    frappe.local.cookie_manager.set_cookie(name,value,max_age=seconds,secure=True,httponly=True,samesite='Strict')


def secret(name):
    value=frappe.local.request.cookies.get(name,'')
    return value if isinstance(value,str) and 40<=len(value)<=128 else ''


def _profile(name,employee=None):
    p=frappe.get_doc('CFG Kanban Operator Profile',name)
    if not p.active or (employee and p.employee!=employee):deny('The paired Operator Profile is no longer active')
    if not cint(p.get('mobile_enabled')):deny('Personal Mobile is disabled in this Operator Profile')
    e=frappe.db.get_value('Employee',p.employee,['status','employee_name','company'],as_dict=True)
    if not e or e.status!='Active':deny('The paired Employee is no longer active')
    return p,e


def company_scope(profile,companies):
    from cfg_kanban.services.adhoc_tasks import company_allowed
    if not companies or len(companies)!=len(set(companies)) or len(companies)>10:deny('Choose one to ten distinct Companies')
    responsibilities={r.responsibility for r in profile.responsibilities if r.responsibility}|{None}
    for company in companies:
        if any(company_allowed(profile,company,r)for r in responsibilities):continue
        # Driver/Logistics already use explicit Company ERP bridge mappings. A
        # device may enrol in that Company, but receives no workflow authority:
        # each Task/route/warehouse/Trip still runs its own exact scope checks.
        from cfg_kanban.services.permission_bridge_model import selected_roles
        mappings=[r for r in profile.get('erp_bridge_roles')or[] if r.company==company]
        active={r.erp_role for r in mappings if r.erp_role and not frappe.get_doc('Role',r.erp_role).disabled}
        usable=any(selected_roles([r],{k:r.get(k)for k in ('company','operation','workstation','responsibility')},active,now_datetime().date())for r in mappings)
        if not usable:deny('Company is outside this active Operator Profile scope')


def mobile_scope(profile,companies,s):
    from cfg_kanban.services.mobile_operations import panels
    actor=dict(settings=s,profile=profile,device=frappe._dict(companies=[frappe._dict(company=c)for c in companies]))
    if any(not panels(actor,c)for c in companies):deny('Enable an eligible mobile panel for every invited Company in the Operator Profile matrix')


def _companies(doc):return [r.company for r in doc.companies]


def _manager(companies):
    frappe.only_for('System Manager')
    if frappe.session.user=='Guest':deny('Office authentication is required')
    for company in companies:frappe.get_doc('Company',company).check_permission('read')


@frappe.whitelist(methods=['POST'])
def issue_invitation(operator_profile,companies,nickname,default_panel='My Tasks',replace_device=None):
    s=settings();companies=frappe.parse_json(companies) if isinstance(companies,str) else companies
    _manager(companies or [])
    profile,_e=_profile(operator_profile);company_scope(profile,companies);mobile_scope(profile,companies,s)
    if default_panel not in PANELS or not str(nickname or '').strip() or len(nickname)>80:frappe.throw('Enter a device nickname and supported default panel')
    if replace_device:
        old=frappe.get_doc(DEVICE,replace_device)
        if old.employee!=profile.employee or set(_companies(old))!=set(companies):deny('Replacement must retain the same Employee and approved Company scope')
    code=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789')for _ in range(16))
    inv=new(INVITE,operator_profile=profile.name,employee=profile.employee,companies=[dict(company=c)for c in companies],
        nickname=nickname.strip(),default_panel=default_panel,code_hash=digest(code),issued_by=frappe.session.user,
        issued_on=now_datetime(),expires_on=now_datetime()+dt.timedelta(minutes=cint(s.invitation_minutes)),replace_device=replace_device)
    shown='-'.join(code[i:i+4]for i in range(0,16,4))
    from cfg_kanban.services.printing import get_qr_svg
    return dict(invitation=inv.name,code=shown,qr_svg=get_qr_svg('CFG:MOBILE:INVITE:'+shown,220),
        expires_on=inv.expires_on,url=origin()+'/kanban-mobile')


@frappe.whitelist(methods=['POST'])
def list_devices():
    frappe.only_for('System Manager')
    rows=frappe.get_list(DEVICE,fields=['name','employee','operator_profile','nickname','state','paired_on','last_activity_on','expires_on','task_notifications_allowed','task_notifications_enabled','push_last_state'],limit_page_length=100,order_by='modified desc')
    visible=[]
    for row in rows:
        d=frappe.get_doc(DEVICE,row.name)
        try:_manager(_companies(d))
        except frappe.PermissionError:continue
        row['companies']=_companies(d);visible.append(row)
    return visible


def _revoke(device,reason,actor):
    if device.state=='Revoked':return
    device.update(dict(state='Revoked',revoked_by=actor,revoked_on=now_datetime(),revocation_reason=reason,session_hash=None,task_notifications_enabled=0,push_subscription=None,push_endpoint_hash=None,push_key_id=None,push_generation=secrets.token_hex(16),push_last_state='Revoked'))
    save(device)
    if device.operator_session:frappe.db.set_value('CFG Kanban Operator Session',device.operator_session,dict(active=0,ended_on=now_datetime(),end_reason='Personal Mobile Revoked'),update_modified=False)


@frappe.whitelist(methods=['POST'])
def revoke_device(device,reason):
    d=frappe.get_doc(DEVICE,device,for_update=True);_manager(_companies(d))
    if not str(reason or '').strip():frappe.throw('A revocation reason is required')
    _revoke(d,reason,frappe.session.user)
    return dict(revoked=True)


def _pending(kind,values):
    raw=secrets.token_urlsafe(40);challenge=secrets.token_urlsafe(32)
    frappe.cache.set_value('cfg-mobile-challenge:'+digest(raw),dict(kind=kind,challenge=challenge,**values),expires_in_sec=120)
    cookie(PENDING_COOKIE,raw,120)
    return challenge


def _take(kind):
    key='cfg-mobile-challenge:'+digest(secret(PENDING_COOKIE))
    # Atomic GETDEL through Lua works with the Redis version used by Frappe v15.
    raw=frappe.cache.eval("local v=redis.call('GET',KEYS[1]);redis.call('DEL',KEYS[1]);return v",1,frappe.cache.make_key(key))
    if not raw:deny('Confirmation expired; begin again')
    import pickle
    data=pickle.loads(raw)
    if data.get('kind')!=kind:deny('Wrong confirmation flow')
    cookie(PENDING_COOKIE,'',0)
    return data


def _invitation(code):
    from cfg_kanban.services.network_display import _rate
    _rate('mobile-code',frappe.local.request.remote_addr,20,600)
    value=str(code or '').removeprefix('CFG:MOBILE:INVITE:').replace('-','').replace(' ','').upper()
    if len(value)!=16 or not value.isalnum():deny('Invitation is invalid, expired or already used')
    name=frappe.db.get_value(INVITE,{'code_hash':digest(value)},'name')
    inv=frappe.get_doc(INVITE,name,for_update=True) if name else None
    if not inv or inv.redeemed_on or get_datetime(inv.expires_on)<=now_datetime():deny('Invitation is invalid, expired or already used')
    return inv


@frappe.whitelist(allow_guest=True,methods=['POST'])
def pairing_preview(code):
    s=request();inv=_invitation(code);p,e=_profile(inv.operator_profile,inv.employee);company_scope(p,_companies(inv));mobile_scope(p,_companies(inv),s)
    challenge=_pending('pair',dict(invitation=inv.name))
    return dict(employee=p.employee,employee_name=e.employee_name,companies=_companies(inv),nickname=inv.nickname,
        temporary_allowed=bool(s.allow_pair_without_passkey),options=dict(challenge=challenge,rp=dict(id=urlsplit(origin()).hostname,name='CFG Kanban Mobile'),
        user=dict(id=__import__('base64').urlsafe_b64encode(inv.name.encode()).decode().rstrip('='),name=p.employee,displayName=e.employee_name),
        pubKeyCredParams=[dict(type='public-key',alg=-7),dict(type='public-key',alg=-257)],timeout=120000,attestation='none',
        authenticatorSelection=dict(residentKey='preferred',userVerification='required')))


def _device(raw=None,lock=False,allow_signed_out=False):
    name=frappe.db.get_value(DEVICE,{'credential_hash':digest(raw or secret(DEVICE_COOKIE))},'name')
    d=frappe.get_doc(DEVICE,name,for_update=lock) if name else None
    if not d or d.state=='Revoked' or (d.state!='Active' and not allow_signed_out) or get_datetime(d.expires_on)<=now_datetime():deny('Device pairing is unavailable or revoked; ask the office to pair it again')
    p,e=_profile(d.operator_profile,d.employee);company_scope(p,_companies(d))
    return d,p,e


def _open_session(d,s):
    _terminal(s)
    raw=secrets.token_urlsafe(40);now=now_datetime();absolute=now+dt.timedelta(hours=cint(s.absolute_session_hours))
    if d.operator_session:frappe.db.set_value('CFG Kanban Operator Session',d.operator_session,dict(active=0,ended_on=now,end_reason='Personal Mobile Renewal'),update_modified=False)
    session=frappe.get_doc(dict(doctype='CFG Kanban Operator Session',employee=d.employee,operator_profile=d.operator_profile,
        terminal_user=s.terminal_user,station='Mobile '+d.name,session_token_hash=digest(secrets.token_urlsafe(48)),started_on=now,
        last_activity_on=now,expires_on=absolute,active=1)).insert(ignore_permissions=True)
    d.update(dict(state='Active',operator_session=session.name,session_hash=digest(raw),session_expires_on=min(absolute,now+dt.timedelta(minutes=cint(s.session_minutes))),session_absolute_on=absolute,last_activity_on=now));save(d)
    cookie(SESSION_COOKIE,raw,cint(s.absolute_session_hours)*3600)


@frappe.whitelist(allow_guest=True,methods=['POST'])
def finish_pairing(credential=None,acknowledge_temporary=False):
    s=request();pending=_take('pair');inv=frappe.get_doc(INVITE,pending['invitation'],for_update=True)
    if inv.redeemed_on or get_datetime(inv.expires_on)<=now_datetime():deny('Invitation expired or already used')
    p,_e=_profile(inv.operator_profile,inv.employee);company_scope(p,_companies(inv));mobile_scope(p,_companies(inv),s)
    proof={}
    if credential:
        from cfg_kanban.integrations.mobile_passkeys import verify
        proof=verify(frappe.conf,dict(operation='register',credential=credential,challenge=pending['challenge'],origin=origin(),rp_id=urlsplit(origin()).hostname))
    elif not (s.allow_pair_without_passkey and cint(acknowledge_temporary)):deny('Create a passkey, or ask an administrator for the temporary pairing fallback')
    raw=secrets.token_urlsafe(40)
    d=new(DEVICE,employee=inv.employee,operator_profile=inv.operator_profile,companies=[dict(company=c)for c in _companies(inv)],
        nickname=inv.nickname,default_panel=inv.default_panel,state='Active',credential_hash=digest(raw),passkey_id=proof.get('credential_id'),
        public_key=proof.get('public_key'),user_handle=__import__('base64').urlsafe_b64encode(inv.name.encode()).decode().rstrip('='),passkey_hash=digest(proof['credential_id']) if proof else None,sign_count=proof.get('sign_count',0),paired_on=now_datetime(),expires_on=now_datetime()+dt.timedelta(days=cint(s.device_days)),
        issued_by=inv.issued_by,redeemed_on=now_datetime(),redeemed_by=p.employee)
    inv.update(dict(redeemed_on=now_datetime(),redeemed_device=d.name));save(inv)
    if inv.replace_device:_revoke(frappe.get_doc(DEVICE,inv.replace_device,for_update=True),'Replaced by authorised invitation',inv.issued_by)
    cookie(DEVICE_COOKIE,raw,cint(s.device_days)*86400);_open_session(d,s)
    return dict(paired=True)


def authenticate(touch=False):
    s=request();_terminal(s);d,p,e=_device(lock=touch)
    now=now_datetime()
    if (not secret(SESSION_COOKIE) or not hmac.compare_digest(d.session_hash or '',digest(secret(SESSION_COOKIE)))
        or not d.session_expires_on or get_datetime(d.session_expires_on)<=now or get_datetime(d.session_absolute_on)<=now):
        deny('Mobile session expired; unlock with your passkey or ask the office to re-pair')
    session=frappe.get_doc('CFG Kanban Operator Session',d.operator_session)
    if (not session.active or session.employee!=p.employee or session.operator_profile!=p.name or not session.expires_on or get_datetime(session.expires_on)<=now or session.terminal_user!=s.terminal_user):deny('Mobile operating session changed; unlock again')
    if touch:
        d.session_expires_on=min(get_datetime(d.session_absolute_on),now+dt.timedelta(minutes=cint(s.session_minutes)));d.last_activity_on=now;save(d)
        frappe.db.set_value('CFG Kanban Operator Session',session.name,'last_activity_on',now,update_modified=False)
    elif not d.last_activity_on or get_datetime(d.last_activity_on)<now-dt.timedelta(seconds=60):
        frappe.db.set_value(DEVICE,d.name,'last_activity_on',now,update_modified=False)
    return dict(device=d,profile=p,employee=e,session=session,settings=s)


@frappe.whitelist(allow_guest=True,methods=['POST'])
def bootstrap():
    s=request()
    if not secret(DEVICE_COOKIE):return dict(state='Unpaired',panels=[])
    d,p,e=_device(allow_signed_out=True)
    try:actor=authenticate()
    except frappe.PermissionError:return dict(state='Locked',has_passkey=bool(d.passkey_id),employee_name=e.employee_name,companies=_companies(d),panels=[])
    from cfg_kanban.services.mobile_operations import panels
    from cfg_kanban.services.mobile_access import can_operate, grant
    from cfg_kanban.services.mobile_adhoc import can_launch
    available=panels(actor);preferred=p.get('mobile_default_panel')or d.default_panel;default=preferred if preferred in available else 'My Tasks' if 'My Tasks'in available else next(iter(available),None)
    custody_enabled=bool(cint(frappe.db.get_single_value('CFG Kanban Settings','enabled')) and cint(frappe.db.get_single_value('CFG Kanban Settings','enable_take_return')))
    return dict(state='Active',employee=p.employee,employee_name=e.employee_name,companies=_companies(d),device_name=d.nickname,panels=available,panels_by_company={c:panels(actor,c)for c in _companies(d)},mobile_permissions={c:{panel:dict(operate=bool(can_operate(p,c,panel)),post_dispatch=bool(cint(grant(p,c,panel).get('post_dispatch'))),post_receipts=bool(cint(grant(p,c,panel).get('post_receipts'))),receive_transfers=bool(cint(grant(p,c,panel).get('receive_transfers'))),receive_supplier=bool(cint(grant(p,c,panel).get('receive_supplier'))))for panel in panels(actor,c)}for c in _companies(d)},default_panel=default,can_create_adhoc={c:bool('My Tasks' in panels(actor,c) and can_launch(p,c))for c in _companies(d)},take_return_by_company={c:bool(custody_enabled and 'My Tasks' in panels(actor,c))for c in _companies(d)})


@frappe.whitelist(allow_guest=True,methods=['POST'])
def unlock_options():
    request();d,_p,_e=_device(allow_signed_out=True)
    if not d.passkey_id:deny('This temporary pairing needs authorised re-pairing after its session expires')
    challenge=_pending('unlock',dict(device=d.name))
    return dict(challenge=challenge,rpId=urlsplit(origin()).hostname,timeout=120000,userVerification='required',allowCredentials=[dict(type='public-key',id=d.passkey_id)])


@frappe.whitelist(allow_guest=True,methods=['POST'])
def unlock(credential):
    s=request();pending=_take('unlock');d,_p,_e=_device(lock=True,allow_signed_out=True)
    if d.name!=pending['device']:deny('Unlock belongs to another phone')
    from cfg_kanban.integrations.mobile_passkeys import verify
    proof=verify(frappe.conf,dict(operation='authenticate',credential=credential,challenge=pending['challenge'],origin=origin(),rp_id=urlsplit(origin()).hostname,
        credential_id=d.passkey_id,user_handle=d.user_handle,public_key=d.public_key,sign_count=cint(d.sign_count)))
    d.sign_count=proof['sign_count'];_open_session(d,s)
    return dict(unlocked=True)


@frappe.whitelist(allow_guest=True,methods=['POST'])
def sign_out():
    request();d,_p,_e=_device(lock=True,allow_signed_out=True)
    d.state='Signed Out';d.session_hash=None;save(d);cookie(SESSION_COOKIE,'',0)
    if d.operator_session:frappe.db.set_value('CFG Kanban Operator Session',d.operator_session,dict(active=0,ended_on=now_datetime(),end_reason='Personal Mobile Sign Out'),update_modified=False)
    return dict(signed_out=True)


def worker_operator(_token=None,action=None,execution=None,operation=None,workstation=None,**kwargs):
    actor=ACTOR.get()
    if not actor or getattr(frappe.local,'request',None) is not None or execution:deny('Invalid private mobile operator context')
    from cfg_kanban.services.operator_auth import ACTION_FLAGS
    p=actor['profile']
    if action and not cint(p.get(ACTION_FLAGS.get(action) or '')):deny('Operator is not authorised for this action')
    for rows,key,value in ((p.allowed_operations,'operation',operation),(p.allowed_workstations,'workstation',workstation)):
        allowed={r.get(key)for r in rows if r.get(key)}
        if allowed and value and value not in allowed:deny('Mobile action is outside the Operator Profile resource scope')
    return p,actor['session']


def after_request(response,request=None):
    path=(request or frappe.local.request).path
    if path.startswith('/kanban-mobile') or path.startswith('/api/method/cfg_kanban.services.mobile_'):
        response.headers.update({'Cache-Control':'no-store, private, max-age=0','Pragma':'no-cache','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Permissions-Policy':'camera=(self), microphone=(self), geolocation=(self)'})

        if path.endswith('/cfg_kanban.services.mobile_identity.service_worker'):
            response.headers['Service-Worker-Allowed']='/kanban-mobile'
        if path == '/kanban-mobile':
            response.headers['Referrer-Policy']='origin'  # Restricted Maps browser keys need only the site origin; no IDs are placed in the URL.


@frappe.whitelist(allow_guest=True,methods=['GET'])
def service_worker():
    """Public constant worker source, with a scope limited to the mobile app."""
    from pathlib import Path
    source=Path(__file__).resolve().parents[1]/'public/js/mobile_network_worker.js'
    frappe.local.response.update(type='download',filename='cfg-mobile-worker.js',display_content_as='inline',
        content_type='application/javascript',filecontent=source.read_bytes())
