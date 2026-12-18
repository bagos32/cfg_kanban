"""Pure mirrored-role decisions. ERPNext metadata is the permission source."""
import hashlib
import json
from datetime import date
from contextvars import ContextVar

ACTOR = ContextVar("cfg_mirrored_role_actor", default=None)
SUPERVISOR_ACTOR = ContextVar("cfg_supervisor_bridge_actor", default=None)

def current_actor():return ACTOR.get()

ACTIONS = frozenset(('select','read','write','create','submit','cancel','amend','print','email','report','export','import','share','delete'))
RESERVED_ROLES = frozenset(('Administrator','Guest','All','Desk User'))


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),default=str).encode()).hexdigest()


def profile_status(assignments):
    """Display configuration only; never infer an operation's effective rights.

    Do not return role names, Company names, executor details or credentials.
    Expired/disabled/scoped roles remain configured; adapters still check them
    for every real request using selected_roles and the owning workflow rules.
    """
    rows = [row for row in assignments if row.get('company') and row.get('erp_role')
            and row.get('erp_role') not in RESERVED_ROLES]
    if not rows:
        return None
    return dict(state='configured', label='Mirror configured',
        role_count=len({row.get('erp_role') for row in rows}),
        company_count=len({row.get('company') for row in rows}),
        message='Mirrored ERP roles are configured. Each supported Kanban operation checks its current Company, role and action permissions. Direct ERPNext permissions are unchanged.')


def selected_roles(assignments, context, active_roles, on_date):
    """Select scoped roles from mapping rows or native Frappe child documents.

    An empty/missing Company never means unrestricted bridge authority.
    Child documents expose .get() and attributes, not dictionary subscription.
    """
    today = date.fromisoformat(str(on_date)[:10])
    result = set()
    if not context.get('company'):
        return []
    for row in assignments:
        role = row.get('erp_role')
        if not role or role in RESERVED_ROLES or role not in active_roles:
            continue
        company = row.get('company')
        if not company or company != context['company']:
            continue
        if any(row.get(key) and row.get(key) != context.get(key)
               for key in ('operation', 'workstation', 'responsibility')):
            continue
        effective_from = row.get('effective_from')
        effective_until = row.get('effective_until')
        if effective_from and date.fromisoformat(str(effective_from)[:10]) > today:
            continue
        if effective_until and date.fromisoformat(str(effective_until)[:10]) < today:
            continue
        result.add(role)
    return sorted(result)


def allowed(permission_rows, roles, action, *, level=0, is_owner=False):
    if action not in ACTIONS:return False
    return any(p.get('role') in roles and int(p.get('permlevel') or 0)==level
        and bool(int(p.get(action) or 0))
        and (action=='create' or not int(p.get('if_owner') or 0) or is_owner)
        for p in permission_rows)


def field_allowed(permission_rows, roles, field, action, *, is_owner=False):
    level=int(field.get('permlevel') or 0)
    # Native creation grants mapped level-zero fields; higher levels require
    # their explicit write permission, including on a newly created document.
    check='write' if action=='create' and level else action
    return allowed(permission_rows,roles,check,level=level,is_owner=is_owner)
