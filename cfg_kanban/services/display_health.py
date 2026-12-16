"""Device-bound render receipts and sampled fleet health. No production writes.

JSON telemetry is ephemeral Redis data; a minute worker persists transitions and
five-minute summaries on app-owned Display records. Browser clocks are not trusted.
"""
import datetime as dt
import hashlib
import json
import math
import secrets

import frappe
from frappe.utils import get_datetime, now_datetime

DEVICE = 'CFG Kanban Display Device'
TTL = 86400
PERSIST_SECONDS = 300
MAX_DEVICES = 2000
STATES = ('Online', 'Offline', 'Stale', 'Pending', 'Disabled', 'Revoked', 'Expired', 'Authorization Required')
POLICY = ('name', 'company', 'dashboard_profile', 'authorized_by', 'authorized_on', 'credential_expiry',
          'device_name', 'location', 'display_theme', 'display_scale', 'stale_seconds', 'page_seconds',
          'reload_revision', 'allowed_networks', 'company_scope_hash')
CODES = {
    'READ_ACCESS': 'The approving user or assigned profile needs office access review.',
    'AUTHORITY_DISABLED': 'The approving office user is disabled or no longer has the required role.',
    'NETWORK_RESTRICTED': 'The browser is outside its allowed network.',
    'DATA_UNAVAILABLE': 'Dashboard data could not be refreshed. Check the existing server error log.',
    'RENDER_FAILED': 'The browser reported a display rendering error.',
    'HIDDEN': 'The browser reported that the display page is hidden.',
    'NO_ACK': 'Waiting for a browser screen-update acknowledgement. Reload older TV pages after upgrade.',
    'STALE_DATA': 'The last acknowledged production snapshot is too old.',
    'CONFIG_CHANGED': 'Waiting for a screen update under the current assigned settings.',
    'NO_CONTACT': 'No recent authenticated contact. This does not prove the physical TV is powered off.',
    'WAITING': 'Approved; waiting for the browser to connect.',
    'PROFILE_UNAVAILABLE': 'The assigned dashboard profile is inactive or no longer matches this Company.',
    'SITE_DISABLED': 'Network displays are disabled in site configuration.',
}
RUNTIME_FIELDS = ('last_connected', 'last_successful_refresh', 'last_snapshot_on', 'last_delivery_on',
                  'last_error_on', 'last_error_code', 'client_state', 'client_state_on', 'active_error', 'render_basis', 'health_interval_seconds',
                  'connection_status', 'health_checked_on')


def _network():
    from cfg_kanban.services import network_display
    return network_display


def _hash(value):
    return hashlib.sha256(str(value).encode()).hexdigest()


def _key(kind, identity):
    return 'cfg-display-health:v1:' + kind + ':' + str(identity)


def _read(key):
    raw = frappe.cache.get(frappe.cache.make_key(key))
    try:
        return json.loads(raw) if raw else None
    except (ValueError, TypeError, UnicodeError):
        return None


def _write(key, value, ttl=TTL):
    frappe.cache.setex(frappe.cache.make_key(key), int(ttl), json.dumps(value, sort_keys=True, default=str))


def _lock(kind, identity):
    return frappe.cache.lock(frappe.cache.make_key(_key(kind, identity)), timeout=5, blocking_timeout=2)


def _stamp():
    return str(now_datetime())


def _age(value, now=None):
    if not value:
        return None
    try:
        return max(0, ((now or now_datetime()) - get_datetime(value)).total_seconds())
    except (ValueError, TypeError):
        return None


def policy_basis(device, profile):
    values = {k: device.get(k) for k in POLICY}
    values['site'] = frappe.local.site
    values['profile_version'] = str(profile.get('modified'))
    return _hash(json.dumps(values, sort_keys=True, default=str))


def _mutate(device, change):
    with _lock('write', device.name):
        state = _read(_key('device', device.name)) or {}
        change(state)
        state['company'] = device.company
        _write(_key('device', device.name), state)
    return state


def _note(device, **updates):
    return _mutate(device, lambda state: state.update(updates))


def contact(device, ip=None):
    _note(device, last_connected=_stamp())
    if ip:
        _write(_key('ip', device.name), {'ip': ip}, 600)


def problem(device, code):
    if code not in CODES:
        code = 'DATA_UNAVAILABLE'
    _note(device, last_connected=_stamp(), last_error_code=code, last_error_on=_stamp(), active_error=code)


def issue(device, profile, snapshot):
    """Receipt proves an authorized snapshot was issued; it grants no data access."""
    now = now_datetime()
    age = max(0, float(snapshot.get('data_age_seconds') or 0))
    fresh = min(int(device.stale_seconds or 90), int(snapshot.get('profile', {}).get('stale_seconds') or 300))
    life = max(1, min(300, fresh - math.ceil(age)))
    receipt = secrets.token_urlsafe(24)
    proof = {'device': device.name, 'company': device.company, 'basis': policy_basis(device, profile),
             'snapshot_on': str(now - dt.timedelta(seconds=age)), 'issued_on': str(now), 'used': False,
             'expires_on': str(now + dt.timedelta(seconds=life))}
    proof.update(snapshot.get('_receipt_scope') or {})
    _write(_key('receipt', _hash(receipt)), proof, life)
    def delivered(state):
        if state.get('active_error') in ('READ_ACCESS', 'AUTHORITY_DISABLED', 'NETWORK_RESTRICTED', 'DATA_UNAVAILABLE'):
            state['active_error'] = ''
        state.update(last_delivery_on=str(now), health_interval_seconds=max(10, int(snapshot.get('profile', {}).get('refresh_seconds') or profile.refresh_interval_seconds or 30)),
                     last_plan_revision=proof.get('plan_revision'), freshness_seconds=fresh)
    _mutate(device, delivered)
    return receipt


def acknowledge(device, profile, receipt):
    if not isinstance(receipt, str) or not 24 <= len(receipt) <= 128:
        return False
    identity = _hash(receipt)
    with _lock('receipt-lock', identity):
        proof = _read(_key('receipt', identity))
        if not proof or proof.get('device') != device.name or proof.get('company') != device.company:
            return False
        if proof.get('basis') != policy_basis(device, profile) or get_datetime(proof['expires_on']) <= now_datetime():
            return False
        if proof.get('plan_revision') and not _network()._receipt_scope(profile, proof):
            return False
        if not proof.get('used'):
            now = now_datetime()
            accepted = [True]
            def rendered(state):
                if state.get('client_state') in ('Hidden', 'Render Error', 'Stale') and state.get('client_state_on') and get_datetime(proof['issued_on']) <= get_datetime(state['client_state_on']):
                    accepted[0] = False
                    return
                if state.get('last_snapshot_on') and get_datetime(proof['snapshot_on']) < get_datetime(state['last_snapshot_on']):
                    return
                state.update(last_successful_refresh=str(now), last_snapshot_on=proof['snapshot_on'],
                    render_basis=proof['basis'], render_plan_revision=proof.get('plan_revision'), client_state='Live', client_state_on=str(now), active_error='')
            _mutate(device, rendered)
            if not accepted[0]:
                return False
            proof['used'] = True
            # A replay acknowledges the original report, never a new screen update.
            _write(_key('receipt', identity), proof, max(1, math.ceil((get_datetime(proof['expires_on']) - now).total_seconds())))
        return True


def client_report(device, state):
    if state not in ('Hidden', 'Render Error', 'Stale'):
        frappe.throw('Unsupported display health report')
    code = {'Hidden': 'HIDDEN', 'Render Error': 'RENDER_FAILED', 'Stale': 'STALE_DATA'}[state]
    _note(device, client_state=state, client_state_on=_stamp(), active_error=code,
          last_error_code=code, last_error_on=_stamp())


def bulk(devices):
    keys = [_key(kind, d.name) for d in devices for kind in ('device', 'ip')]
    raw = frappe.cache.mget([frappe.cache.make_key(k) for k in keys]) if keys else []
    result = {}
    for index, device in enumerate(devices):
        values = []
        for item in raw[index * 2:index * 2 + 2]:
            try:
                values.append(json.loads(item) if item else {})
            except (ValueError, TypeError, UnicodeError):
                values.append({})
        meta = {k: device.get(k) for k in RUNTIME_FIELDS if device.get(k) is not None}
        cached = values[0] if values and values[0].get('company') == device.company else {}
        meta.update(cached)
        # Redis IPs expire after ten minutes and are never persisted to SQL.
        meta['ip'] = (values[1] if len(values) > 1 else {}).get('ip') if cached else None
        result[device.name] = meta
    return result


def describe(device, meta, profile, now=None):
    now = now or now_datetime()
    code = ''
    stale = max(30, min(300, int(device.stale_seconds or 90), int(meta.get('freshness_seconds') or 300)))
    interval = max(10, int(meta.get('health_interval_seconds') or profile.get('refresh_interval_seconds') or 30))
    offline_after = max(90, min(7200, interval * 3))
    contact_age = _age(meta.get('last_connected'), now)
    snapshot_age = _age(meta.get('last_snapshot_on'), now)
    expiry = get_datetime(device.credential_expiry)
    if device.state == 'Revoked':
        status = 'Revoked'
    elif device.state == 'Disabled':
        status = 'Disabled'
    elif device.state == 'Awaiting Pairing':
        status, code = 'Pending', 'WAITING'
    elif expiry <= now:
        status = 'Expired'
    elif frappe.conf.get('cfg_network_display_enabled') not in (True, 1, '1'):
        status, code = 'Disabled', 'SITE_DISABLED'
    elif not profile or not profile.get('active') or (profile.get('company') != device.company and not device.get('company_scope_hash')):
        status, code = 'Authorization Required', 'PROFILE_UNAVAILABLE'
    elif contact_age is None:
        status, code = ('Pending', 'WAITING') if device.authorized_on and (_age(device.authorized_on, now) or 0) < 300 else ('Offline', 'NO_CONTACT')
    elif contact_age > offline_after:
        status, code = 'Offline', 'NO_CONTACT'
    elif meta.get('active_error') in ('READ_ACCESS', 'AUTHORITY_DISABLED', 'NETWORK_RESTRICTED'):
        status, code = 'Authorization Required', meta['active_error']
    elif meta.get('active_error'):
        status, code = 'Stale', meta['active_error']
    elif meta.get('render_basis') != policy_basis(device, profile) or meta.get('last_plan_revision') != meta.get('render_plan_revision'):
        status, code = 'Stale', 'CONFIG_CHANGED' if meta.get('last_successful_refresh') else 'NO_ACK'
    elif snapshot_age is None or snapshot_age >= stale:
        status, code = 'Stale', 'STALE_DATA'
    elif meta.get('client_state') != 'Live':
        status, code = 'Stale', 'NO_ACK'
    else:
        status = 'Online'
    days = max(0, math.ceil((expiry - now).total_seconds() / 86400))
    return {'connection': status, 'diagnostic_code': code, 'diagnostic': CODES.get(code, ''),
            'last_connected': meta.get('last_connected'), 'last_successful_refresh': meta.get('last_successful_refresh'),
            'last_snapshot_on': meta.get('last_snapshot_on'), 'last_error_on': meta.get('last_error_on'),
            'last_error_code': meta.get('last_error_code'), 'last_error': CODES.get(meta.get('last_error_code'), ''),
            'last_ip': meta.get('ip'), 'contact_age_seconds': contact_age, 'snapshot_age_seconds': snapshot_age,
            'offline_after_seconds': offline_after, 'credential_days_left': days,
            'expiry_warning': device.state == 'Active' and 0 < days <= 7}


def profiles(devices):
    names = sorted({d.dashboard_profile for d in devices})
    # Policy metadata only, scoped to already authorized Device rows; no business
    # data or extra Profile fields are exposed through this internal lookup.
    return {r.name: r for r in frappe.get_all('CFG Kanban Dashboard Profile',
        filters={'name': ['in', names or ['__none__']]},
        fields=['name', 'modified', 'active', 'company', 'view_type', 'refresh_interval_seconds'], limit_page_length=MAX_DEVICES + 1)}


def monitor_displays():
    """Minute sampling, immutable state-change history and five-minute persistence."""
    net = _network()
    rows = frappe.get_all(DEVICE, fields=['*'], order_by='name asc', limit_page_length=MAX_DEVICES + 1)
    if len(rows) > MAX_DEVICES:
        frappe.throw('Display monitoring exceeds 2000 devices; split the deployment scope')
    metadata = bulk(rows)
    versions = profiles(rows)
    for row in rows:
        meta = metadata[row.name]
        status = describe(row, meta, versions.get(row.dashboard_profile) or {})
        changed = row.get('connection_status') != status['connection']
        due = (_age(row.get('health_checked_on')) or 0) >= PERSIST_SECONDS or not row.get('health_checked_on')
        error_changed = bool(meta.get('last_error_on') and (not row.get('last_diagnostic_logged_on') or get_datetime(meta['last_error_on']) > get_datetime(row.last_diagnostic_logged_on)) and (meta.get('last_error_code') != row.get('last_error_code') or not row.get('last_diagnostic_logged_on') or (_age(row.last_diagnostic_logged_on) or 0) >= 300))
        if not (changed or due or error_changed):
            continue
        device = net._lock(DEVICE, row.name)
        # Configuration may have changed while waiting for the lock.
        if any(str(device.get(k)) != str(row.get(k)) for k in (*POLICY, 'state')):
            continue
        # Overlapping scheduled jobs must not duplicate transitions or summaries.
        changed = device.get('connection_status') != status['connection']
        due = not device.get('health_checked_on') or (_age(device.health_checked_on) or 0) >= PERSIST_SECONDS
        error_changed = bool(meta.get('last_error_on') and
            (not device.get('last_diagnostic_logged_on') or get_datetime(meta['last_error_on']) > get_datetime(device.last_diagnostic_logged_on)) and
            (meta.get('last_error_code') != device.get('last_error_code') or not device.get('last_diagnostic_logged_on') or (_age(device.last_diagnostic_logged_on) or 0) >= 300))
        if not (changed or due or error_changed):
            continue
        previous = device.get('connection_status')
        for key in RUNTIME_FIELDS:
            if key not in ('connection_status', 'health_checked_on'):
                device.set(key, meta.get(key))
        device.connection_status = status['connection']
        device.health_checked_on = now_datetime()
        if error_changed:
            device.last_diagnostic_logged_on = now_datetime()
        net._save(device)
        if changed:
            net._event(device, 'Connection State Observed', from_state=previous or 'Unknown',
                to_state=status['connection'], diagnostic_code=status['diagnostic_code'])
        if error_changed and meta.get('last_error_code') in CODES:
            net._event(device, 'Display Diagnostic', diagnostic_code=meta['last_error_code'])
