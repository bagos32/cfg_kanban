"""Browser-only device credentials. No ERP login or operator authority is granted.

Only pairing/configuration writes these app-owned records. Data polls authenticate
from HttpOnly cookies, then delegate native read checks to the approving office user.
"""
import contextlib
import contextvars
import datetime as dt
import hashlib
import ipaddress
import json
import secrets
from urllib.parse import urlsplit

import frappe
from frappe.utils import get_datetime, now_datetime
from cfg_kanban.services.display_read_access import readable_rows

DEVICE = 'CFG Kanban Display Device'
PAIR = 'CFG Kanban Display Pairing'
CREDENTIAL = 'CFG Kanban Display Credential'
EVENT = 'CFG Kanban Display Event'
PENDING_COOKIE = '__Host-cfg_display_pending'
DEVICE_COOKIE = '__Host-cfg_display'
PAIR_SECONDS = 300
MANAGERS = ('System Manager', 'Manufacturing Manager')
_TRUSTED_WRITE = contextvars.ContextVar('cfg_display_write', default=False)
_RATE = "local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],ARGV[1]) end; return n"
OPTIONS = {'dashboard_profile', 'location', 'display_scale', 'stale_seconds',
           'page_seconds', 'allowed_networks', 'notes', 'device_name', 'display_theme'}


def digest(value):
    return hashlib.sha256(str(value).encode()).hexdigest()


def guard_write():
    if not _TRUSTED_WRITE.get():
        frappe.throw('Display records are controlled; use Display Manager', frappe.PermissionError)


@contextlib.contextmanager
def _writing():
    token = _TRUSTED_WRITE.set(True)
    try:
        yield
    finally:
        _TRUSTED_WRITE.reset(token)


def _save(doc):
    with _writing():
        return doc.insert(ignore_permissions=True) if doc.is_new() else doc.save(ignore_permissions=True)


def _new(doctype, **values):
    return _save(frappe.get_doc(dict(doctype=doctype, **values)))


def _event(device, kind, reason='', **details):
    _new(EVENT, display_device=device.name, company=device.company, event_type=kind,
         actor=frappe.session.user, occurred_on=now_datetime(), reason=reason,
         details=json.dumps(details, sort_keys=True))


def _lock(doctype, name):
    if doctype not in (PAIR, DEVICE):
        raise ValueError('Invalid display lock')
    # A current locking read avoids stale repeatable-read snapshots after another
    # office/browser transaction has already consumed this pairing request.
    return frappe.get_doc(doctype, name, for_update=True)


def _rate(kind, identity, limit, seconds):
    cache = frappe.cache
    key = cache.make_key('cfg-display-rate:' + kind + ':' + digest(identity))
    if int(cache.eval(_RATE, 1, key, seconds)) > limit:
        frappe.throw('Display request limit reached; wait before retrying', frappe.RateLimitExceededError)


def _client_ip():
    """Forwarded addresses are trusted only behind explicitly listed proxies."""
    request = frappe.local.request
    actual = ipaddress.ip_address(request.remote_addr)
    trusted = _networks(frappe.conf.get('cfg_display_trusted_proxies') or '')
    if any(actual in network for network in trusted):
        chain = (request.headers.get('X-Forwarded-For') or str(actual)).split(',')
        for value in reversed(chain):
            if not any(actual in network for network in trusted):
                break
            try:
                actual = ipaddress.ip_address(value.strip())
            except ValueError:
                frappe.throw('Invalid display network address', frappe.PermissionError)
    return str(actual)


def _networks(value):
    try:
        return [ipaddress.ip_network(v.strip(), strict=False) for v in value.replace(',', '\n').splitlines() if v.strip()]
    except (ValueError, AttributeError):
        frappe.throw('Allowed networks must be IP addresses or CIDR networks')


def _request():
    if frappe.conf.get('cfg_network_display_enabled') not in (True, 1, '1'):
        frappe.throw('Network displays are not enabled on this site', frappe.PermissionError)
    request = frappe.local.request
    origin = urlsplit(frappe.utils.get_url())
    if origin.scheme != 'https':
        frappe.throw('Network displays require HTTPS', frappe.PermissionError)
    expected = origin.scheme + '://' + origin.netloc
    if request.headers.get('Origin') != expected or request.headers.get('Sec-Fetch-Site') == 'cross-site':
        frappe.throw('Use the display from its own HTTPS site', frappe.PermissionError)
    _rate('requests', _client_ip(), 1200, 60)


def after_request(response, request=None):
    path = (request or frappe.local.request).path
    if path == '/kanban-display' or path.startswith('/api/method/cfg_kanban.services.network_display.'):
        response.headers.update({'Cache-Control': 'no-store, private, max-age=0', 'Pragma': 'no-cache',
            'Referrer-Policy': 'no-referrer', 'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY'})
        if path == '/kanban-display':
            response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"


def _cookie(name, value, seconds):
    frappe.local.cookie_manager.set_cookie(name, value, max_age=seconds,
        secure=True, httponly=True, samesite='Strict')


def _secret(name):
    value = frappe.local.request.cookies.get(name, '')
    return value if isinstance(value, str) and 40 <= len(value) <= 128 else ''


def _manager():
    frappe.only_for(MANAGERS)
    if frappe.session.user == 'Guest':
        frappe.throw('Office authorization is required', frappe.PermissionError)


def _readable(doctype, name, user=None):
    if not name or not readable_rows(doctype, filters={'name': name}, fields=['name'],
                                      user=user or frappe.session.user, limit_page_length=1):
        frappe.throw('Display scope is not readable by its authorizing user', frappe.PermissionError)


def profile_scope(name, company, user):
    _readable('Company', company, user)
    _readable('CFG Kanban Dashboard Profile', name, user)
    profile = frappe.get_doc('CFG Kanban Dashboard Profile', name)
    if not profile.active or profile.company != company or profile.view_type not in (
            'Station Display', 'Plant Queue', 'Supervisor Sequence Control', 'Sales Order Delivery Queue', 'Service Task Floor', 'Process Synchronization Board'):
        frappe.throw('Use an active supported Dashboard Profile with this exact Company', frappe.PermissionError)
    if profile.view_type == 'Process Synchronization Board':
        from cfg_kanban.services.process_sync_board import validate_scope
        validate_scope(profile,user)
        return profile
    if profile.view_type == 'Service Task Floor':
        from cfg_kanban.services.service_task_floor import validate_scope
        validate_scope(profile, user)
        return profile
    if profile.view_type == 'Sales Order Delivery Queue':
        from cfg_kanban.services.sales_delivery_queue import validate_scope
        validate_scope(profile, user)
        return profile
    selected = [r for r in profile.workstations if r.enabled]
    if not 1 <= len(selected) <= 50 or not 1 <= int(profile.queue_depth or 5) <= 20:
        frappe.throw('Display demonstration supports 1–50 workstations and queue depth 1–20')
    names = [r.workstation for r in selected]
    visible = readable_rows('Workstation', filters={'name': ['in', names]}, fields=['name'], user=user, limit_page_length=51)
    if set(names) != {r.name for r in visible}:
        frappe.throw('The display authorizing user cannot read every selected Workstation', frappe.PermissionError)
    if profile.warehouse:
        _readable('Warehouse', profile.warehouse, user)
        if frappe.db.get_value('Warehouse', profile.warehouse, 'company') != company:
            frappe.throw('Display Warehouse belongs to another Company')
    if profile.customer:
        _readable('Customer', profile.customer, user)
    if profile.item_group:
        _readable('Item Group', profile.item_group, user)
    return profile


def _settings(values):
    result = {k: values[k] for k in OPTIONS if k in values}
    for key, default, low, high in [('display_scale', 100, 75, 150), ('stale_seconds', 90, 30, 300), ('page_seconds', 15, 5, 60)]:
        result[key] = int(result.get(key) or default)
        if not low <= result[key] <= high:
            frappe.throw(f'{key} must be between {low} and {high}')
    if result.get('display_theme', 'Dark') not in ('Dark', 'Light'):
        frappe.throw('Choose Dark or Light display theme')
    _networks(result.get('allowed_networks') or '')
    return result


def _pairing_ip_limit():
    # Factory TVs commonly share one NAT/proxy address. Keep a bounded aggregate
    # burst without treating that address as browser identity or authorization.
    raw = frappe.conf.get('cfg_display_pairing_ip_limit')
    try:
        value = int(60 if raw is None else raw)
    except (ValueError, TypeError):
        frappe.throw('cfg_display_pairing_ip_limit must be an integer between 3 and 120')
    if not 3 <= value <= 120:
        frappe.throw('cfg_display_pairing_ip_limit must be between 3 and 120')
    return value


@frappe.whitelist(allow_guest=True, methods=['POST'])
def begin_pairing():
    _request()
    pending = _secret(PENDING_COOKIE)
    if pending:
        rows = frappe.get_all(PAIR, filters={'pending_hash': digest(pending)}, fields=['name'], limit_page_length=1)
        if rows:
            pair = _lock(PAIR, rows[0].name)
            if get_datetime(pair.expires_on) > now_datetime():
                state = _pair_state(pair, pending)
                if state['state'] != 'Revoked':
                    return state
    _rate('pair-new', _client_ip(), _pairing_ip_limit(), PAIR_SECONDS)
    pending = secrets.token_urlsafe(48)
    for _ in range(10):
        code = f'{secrets.randbelow(1000000):06d}'
        if not frappe.db.exists(PAIR, {'pairing_code': code}):
            break
    else:
        frappe.throw('Pairing is busy; retry later')
    # UNIQUE pairing_code also prevents a simultaneous collision. A collision is a
    # safe failed transaction, never approval of the wrong browser.
    pair = _new(PAIR, pending_hash=digest(pending), pairing_code=code,
                expires_on=now_datetime() + dt.timedelta(seconds=PAIR_SECONDS), state='Pending')
    _cookie(PENDING_COOKIE, pending, PAIR_SECONDS)
    return _pair_state(pair, pending)


def _pair_state(pair, pending):
    remaining = max(0, int((get_datetime(pair.expires_on) - now_datetime()).total_seconds()))
    if not remaining:
        return {'state': 'Expired', 'expires_in': 0}
    if pair.state in ('Approved', 'Claimed'):
        device = frappe.get_doc(DEVICE, pair.display_device)
        credential_name = frappe.db.get_value(CREDENTIAL, {'token_hash': pair.pending_hash}, 'name')
        credential = frappe.get_doc(CREDENTIAL, credential_name) if credential_name else None
        if not credential or credential.revoked_on or credential.display_device != device.name:
            return {'state': 'Revoked'}
        if device.state != 'Active' or get_datetime(device.credential_expiry) <= now_datetime():
            return {'state': 'Revoked'}
        if pair.state == 'Approved':
            pair.state = 'Claimed'
            _save(pair)
            _event(device, 'Browser Paired')
        _cookie(DEVICE_COOKIE, pending, max(0, int((get_datetime(device.credential_expiry) - now_datetime()).total_seconds())))
        _cookie(PENDING_COOKIE, '', 0)
        return {'state': 'Active'}
    return {'state': 'Pending', 'pairing_code': pair.pairing_code, 'expires_in': remaining}


@frappe.whitelist(allow_guest=True, methods=['POST'])
def pairing_status():
    _request()
    pending = _secret(PENDING_COOKIE)
    if not pending:
        return {'state': 'Unpaired'}
    _rate('pair-status', digest(pending), 30, 60)
    name = frappe.db.get_value(PAIR, {'pending_hash': digest(pending)}, 'name')
    return _pair_state(_lock(PAIR, name), pending) if name else {'state': 'Unpaired'}


@frappe.whitelist(methods=['POST'])
def register_display(pairing_code, device_name, company, location, dashboard_profile,
                     settings=None, replace_device=None, reason='', replace_confirmed=0):
    _manager()
    _rate('approve', frappe.session.user, 10, 300)
    code = str(pairing_code).strip()
    if len(code) != 6 or not code.isdigit():
        frappe.throw('Enter the six-digit code displayed on the browser')
    name = frappe.db.get_value(PAIR, {'pairing_code': code}, 'name')
    if not name:
        frappe.throw('Pairing code is unavailable or expired')
    pair = _lock(PAIR, name)
    if get_datetime(pair.expires_on) <= now_datetime():
        frappe.throw('Pairing code has expired; use the current browser code')
    if pair.state != 'Pending':
        frappe.throw('This pairing code has already been authorized')
    profile_scope(dashboard_profile, company, frappe.session.user)
    if not str(device_name).strip() or not str(location).strip():
        frappe.throw('Device Name and physical Location are required')
    values = _settings(frappe.parse_json(settings) if isinstance(settings, str) else (settings or {}))
    values.update(device_name=str(device_name).strip(), company=company, location=str(location).strip(),
                  dashboard_profile=dashboard_profile, authorized_by=frappe.session.user,
                  authorized_on=now_datetime(), state='Active', credential_expiry=now_datetime() + dt.timedelta(days=30))
    if replace_device:
        if replace_confirmed not in (True, 1, '1'):
            frappe.throw('Confirm replacement of the existing Display browser; use Register New Display for another TV')
        device = _lock(DEVICE, replace_device)
        _readable(DEVICE, device.name)
        if device.company != company or not str(reason).strip():
            frappe.throw('Re-pairing requires the same Company and a reason')
        _revoke_credentials(device)
        device.update(values)
        _save(device)
    else:
        device = _new(DEVICE, **values)
    _new(CREDENTIAL, token_hash=pair.pending_hash, display_device=device.name, expires_on=device.credential_expiry)
    pair.state = 'Approved'
    pair.display_device = device.name
    _save(pair)
    _event(device, 'Authorized' if not replace_device else 'Credential Rotated', reason,
           profile=dashboard_profile, location=location)
    return {'device': device.name, 'state': device.state}


def _revoke_credentials(device):
    for row in frappe.get_all(CREDENTIAL, filters={'display_device': device.name, 'revoked_on': ['is', 'not set']}, pluck='name'):
        credential = frappe.get_doc(CREDENTIAL, row)
        credential.revoked_on = now_datetime()
        _save(credential)


@frappe.whitelist(methods=['POST'])
def configure_display(device_name, action, reason, settings=None):
    _manager()
    if not str(reason).strip():
        frappe.throw('A reason is required')
    _readable(DEVICE, device_name)
    device = _lock(DEVICE, device_name)
    if action == 'Configure':
        values = _settings(frappe.parse_json(settings) if isinstance(settings, str) else (settings or {}))
        profile_scope(values.get('dashboard_profile') or device.dashboard_profile, device.company, frappe.session.user)
        device.update(values)
        device.authorized_by = frappe.session.user
        device.authorized_on = now_datetime()
    elif action in ('Revoke', 'Require Re-pair'):
        _revoke_credentials(device)
        device.state = 'Revoked'
    elif action in ('Enable', 'Disable'):
        if device.state == 'Revoked' or get_datetime(device.credential_expiry) <= now_datetime():
            frappe.throw('Re-pair this browser to restore its credential')
        device.state = 'Active' if action == 'Enable' else 'Disabled'
    elif action == 'Reload':
        device.reload_revision = int(device.reload_revision or 0) + 1
    else:
        frappe.throw('Unsupported display action')
    _save(device)
    _event(device, action, reason, profile=device.dashboard_profile)
    return {'device': device.name, 'state': device.state}


def _health():
    from cfg_kanban.services import display_health
    return display_health


def _auth_failure(device, state):
    # At most one sanitized event of each kind per device per five minutes.
    # No token, IP, browser key, document contents or exception locals are logged.
    code = {'Read Scope Rejected': 'READ_ACCESS', 'Authority Disabled': 'AUTHORITY_DISABLED',
            'Network Restricted': 'NETWORK_RESTRICTED'}.get(state)
    if code:
        _health().problem(device, code)
    key = frappe.cache.make_key('cfg-display-denied:' + device.name + ':' + state)
    if int(frappe.cache.eval(_RATE, 1, key, 300)) == 1:
        _event(device, 'Authorization Rejected', outcome=state)


def _authenticate():
    secret = _secret(DEVICE_COOKIE)
    if not secret:
        return None, 'Unpaired'
    name = frappe.db.get_value(CREDENTIAL, {'token_hash': digest(secret)}, 'name')
    if not name:
        return None, 'Revoked'
    credential = frappe.get_doc(CREDENTIAL, name)
    device = frappe.get_doc(DEVICE, credential.display_device)
    if credential.revoked_on or device.state != 'Active':
        state = 'Disabled' if device.state == 'Disabled' else 'Revoked'
        _auth_failure(device, state)
        return None, state
    if min(get_datetime(credential.expires_on), get_datetime(device.credential_expiry)) <= now_datetime():
        _auth_failure(device, 'Expired')
        return None, 'Expired'
    networks = _networks(device.allowed_networks or '')
    if networks and not any(ipaddress.ip_address(_client_ip()) in n for n in networks):
        _auth_failure(device, 'Network Restricted')
        return None, 'Network Restricted'
    if not frappe.db.get_value('User', device.authorized_by, 'enabled') or not set(
            frappe.get_roles(device.authorized_by)).intersection(MANAGERS):
        _auth_failure(device, 'Authority Disabled')
        return None, 'Authorization Required'
    return device, 'Active'


@frappe.whitelist(allow_guest=True, methods=['POST'])
def display_data(render_receipt=None):
    _request()
    device, state = _authenticate()
    if not device:
        return {'state': state}
    _rate('data', device.name, 12, 60)
    from cfg_kanban.services.display_production import snapshot
    health = _health()
    health.contact(device, _client_ip())
    acknowledged = False
    try:
        profile = profile_scope(device.dashboard_profile, device.company, device.authorized_by)
        if render_receipt:
            acknowledged = health.acknowledge(device, profile, render_receipt)
        if profile.view_type == 'Process Synchronization Board':
            from cfg_kanban.services.process_sync_board import snapshot as resource_snapshot
            result = resource_snapshot(profile,device.authorized_by)
        elif profile.view_type == 'Service Task Floor':
            from cfg_kanban.services.service_task_floor import snapshot as task_snapshot
            result = task_snapshot(profile, device.authorized_by)
        elif profile.view_type == 'Sales Order Delivery Queue':
            from cfg_kanban.services.sales_delivery_queue import snapshot as sales_snapshot
            result = sales_snapshot(profile, device.authorized_by)
        else:
            result = snapshot(device, profile)
    except frappe.PermissionError:
        _auth_failure(device, 'Read Scope Rejected')
        return {'state': 'Authorization Required'}
    except Exception:
        health.problem(device, 'DATA_UNAVAILABLE')
        raise
    # Telemetry and device-bound receipts stay in Redis; no SQL poll heartbeat.
    receipt = health.issue(device, profile, result)
    return dict(state='Active', render_receipt=receipt, acknowledged=acknowledged, device=dict(name=device.device_name, location=device.location,
        display_scale=device.display_scale, display_theme=device.display_theme, page_seconds=device.page_seconds,
        stale_seconds=min(device.stale_seconds,result['profile']['stale_seconds']) if result.get('mode')=='process_synchronization' else device.stale_seconds, reload_revision=device.reload_revision), **result)


@frappe.whitelist(allow_guest=True, methods=['POST'])
def report_display(render_receipt=None, client_state=None):
    _request()
    device, state = _authenticate()
    if not device:
        return {'state': state, 'acknowledged': False}
    _rate('health-report', device.name, 12, 60)
    try:
        profile = profile_scope(device.dashboard_profile, device.company, device.authorized_by)
    except frappe.PermissionError:
        _auth_failure(device, 'Read Scope Rejected')
        return {'state': 'Authorization Required', 'acknowledged': False}
    health = _health()
    health.contact(device, _client_ip())
    if client_state in ('Hidden', 'Render Error', 'Stale'):
        health.client_report(device, client_state)
        return {'state': 'Active', 'acknowledged': False}
    if client_state not in (None, '', 'Live'):
        frappe.throw('Unsupported display health report')
    return {'state': 'Active', 'acknowledged': health.acknowledge(device, profile, render_receipt)}


def _page(value, default, low, high):
    try:
        value = int(default if value in (None, '') else value)
    except (ValueError, TypeError):
        frappe.throw('Use a valid display page number/size')
    return max(low, min(high, value))


@frappe.whitelist()
def manager_state(company=None, profile=None, location=None, status=None, start=0, page_length=50, selected_device=None):
    _manager()
    health = _health()
    _rate('manager-read', frappe.session.user, 60, 60)
    filters = {}
    if company:
        _readable('Company', company)
        filters['company'] = company
    if profile:
        _readable('CFG Kanban Dashboard Profile', profile)
        filters['dashboard_profile'] = profile
    if location:
        if not isinstance(location, str) or len(location) > 100:
            frappe.throw('Location filter must be at most 100 characters')
        filters['location'] = ['like', '%' + location.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%']
    if status and status not in health.STATES:
        frappe.throw('Choose a valid display status')
    fields = ['name', 'device_name', 'company', 'location', 'dashboard_profile', 'state', 'credential_expiry',
        'authorized_by', 'authorized_on', 'display_scale', 'page_seconds', 'stale_seconds', 'display_theme',
        'allowed_networks', 'notes', 'reload_revision', *health.RUNTIME_FIELDS]
    fields = list(dict.fromkeys(fields))
    rows = frappe.get_list(DEVICE, filters=filters, fields=fields, limit_page_length=health.MAX_DEVICES + 1,
                           order_by='device_name asc, name asc')
    limited = len(rows) > health.MAX_DEVICES
    rows = rows[:health.MAX_DEVICES]
    metadata = health.bulk(rows)
    profiles = health.profiles(rows)
    summary = dict(registered=len(rows), authorized=0, expiring_soon=0, **{s: 0 for s in health.STATES})
    for row in rows:
        row.update(health.describe(row, metadata.get(row.name) or {}, profiles.get(row.dashboard_profile) or {}))
        summary[row.connection] += 1
        summary['authorized'] += row.state == 'Active' and get_datetime(row.credential_expiry) > now_datetime()
        summary['expiring_soon'] += bool(row.expiry_warning)
    visible = [row for row in rows if not status or row.connection == status]
    start = _page(start, 0, 0, health.MAX_DEVICES)
    length = _page(page_length, 50, 1, 100)
    selected_accessible = True
    if selected_device and selected_device not in {r.name for r in rows}:
        selected_accessible = bool(frappe.get_list(DEVICE, filters={'name': selected_device}, fields=['name'], limit_page_length=1))
    unassigned = None
    if not company and not profile and not location and set(frappe.get_roles()).intersection({'System Manager', 'Administrator'}):
        # Unassigned browser requests have no Company yet. Only site administrators
        # see this site-wide count; no codes, secrets, names or IPs are exposed.
        unassigned = frappe.db.count(PAIR, {'state': 'Pending', 'expires_on': ['>', now_datetime()]})
    return {'devices': visible[start:start + length], 'summary': summary, 'total_matching': len(visible),
        'start': start, 'page_length': length, 'has_more': start + length < len(visible), 'limited': limited,
        'pending_unassigned': unassigned, 'selected_accessible': selected_accessible, 'refresh_seconds': 15,
        'updated_on': str(now_datetime()), 'pairing_seconds': PAIR_SECONDS,
        'enabled': frappe.conf.get('cfg_network_display_enabled') in (True, 1, '1')}


@frappe.whitelist()
def display_history(device_name, start=0):
    _manager()
    _rate('history-read', frappe.session.user, 60, 60)
    _readable(DEVICE, device_name)
    device = frappe.get_doc(DEVICE, device_name)
    start = _page(start, 0, 0, 100000)
    rows = frappe.get_list(EVENT, filters={'display_device': device.name, 'company': device.company},
        fields=['name', 'event_type', 'actor', 'occurred_on', 'reason', 'details'],
        order_by='occurred_on desc, creation desc, name desc', limit_start=start, limit_page_length=26)
    events = []
    allowed = {'from_state', 'to_state', 'diagnostic_code', 'profile', 'location', 'fields', 'outcome'}
    for row in rows[:25]:
        try:
            details = json.loads(row.details or '{}')
            details = {k: v for k, v in details.items() if k in allowed} if isinstance(details, dict) else {}
        except (ValueError, TypeError):
            details = {}
        if details.get('outcome') not in ('Revoked', 'Disabled', 'Expired', 'Network Restricted', 'Authority Disabled', 'Read Scope Rejected'):
            details.pop('outcome', None)
        code = details.get('diagnostic_code')
        events.append({'name': row.name, 'event_type': row.event_type, 'actor': row.actor,
            'occurred_on': row.occurred_on, 'reason': row.reason, 'details': details,
            'diagnostic': _health().CODES.get(code, '')})
    return {'events': events, 'has_more': len(rows) > 25, 'next_start': start + 25}
