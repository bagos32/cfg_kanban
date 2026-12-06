"""Mirrored ERP roles, scoped to a validated Kanban operation. No native grants.

No permission hook returns True, no browser user is elevated, and no User/Role
record is written here. Only approved adapters consume these decisions.
"""
import json
from contextlib import contextmanager

import frappe
from frappe.utils import cint, getdate, get_datetime, now_datetime
from cfg_kanban.services import permission_bridge_model as model

BRIDGE='CFG Kanban Permission Bridge'
JOB='CFG Kanban Bridge Job'
MODE='Mirrored ERP Roles'
_CONTEXT=model.ACTOR


def _deny(message):
    frappe.throw(message,frappe.PermissionError)


def validate_setup(doc):
    frappe.only_for('System Manager')
    if not doc.company or doc.execution_user in (None,'','Administrator','Guest'):
        _deny('Select a Company and a dedicated ERP execution user')
    user=frappe.get_doc('User',doc.execution_user)
    if not user.enabled or user.user_type!='System User':
        _deny('The bridge execution user must be an enabled System User')
    if user.name==frappe.session.user:
        _deny('The bridge execution user must be separate from the setup user')
    # The profile is authority for one Company, even if the service user's native
    # rights cover more. Do not create/modify its Role or User Permission rows.


def validate_assignments(doc):
    before=doc.get_doc_before_save()
    rows=[{k:r.get(k) for k in ('erp_role','company','operation','workstation','responsibility','effective_from','effective_until')} for r in doc.get('erp_bridge_roles') or []]
    old=[{k:r.get(k) for k in ('erp_role','company','operation','workstation','responsibility','effective_from','effective_until')} for r in (before.get('erp_bridge_roles') or [])] if before else []
    identity_changed=bool(before and (rows or old) and before.employee!=doc.employee)
    if identity_changed or model.fingerprint(rows)!=model.fingerprint(old):frappe.only_for('System Manager')
    seen=set()
    for row in rows:
        key=model.fingerprint(row)
        if key in seen:_deny('Duplicate mirrored ERP Role assignment')
        seen.add(key)
        if not row['company'] or not row['erp_role'] or row['erp_role'] in model.RESERVED_ROLES:
            _deny('Mirrored roles need an explicit Company and a non-automatic ERPNext Role')
        role=frappe.get_doc('Role',row['erp_role'])
        if role.disabled:_deny('A disabled ERPNext Role cannot be mirrored')
        if row['effective_from'] and row['effective_until'] and getdate(row['effective_until'])<getdate(row['effective_from']):
            _deny('Mirrored role Effective Until cannot be before Effective From')


def _blocked_user(user):
    if (user and user != 'Guest' and frappe.db.exists('DocType', 'CFG Kanban Mobile Settings')
            and frappe.db.get_single_value('CFG Kanban Mobile Settings', 'terminal_user') == user):
        return True
    return bool(user and user!='Guest' and frappe.db.table_exists(BRIDGE)
        and frappe.db.exists(BRIDGE,{'execution_user':user}))


def deny_execution_user_http():
    """Auth hook runs after cookie/API authentication. It never grants access."""
    if _blocked_user(frappe.session.user):
        _deny('This identity is reserved for private Kanban execution and cannot use HTTP')


def deny_execution_user_login(login_manager):
    if _blocked_user(login_manager.user):
        _deny('This identity is reserved for private Kanban execution')


def configuration(run):
    from cfg_kanban.services.doctype_action_runs import assert_pinned_snapshot_compatible
    snapshot=assert_pinned_snapshot_compatible(run)
    config=snapshot.get('configuration') or {}
    return config if config.get('permission_mode')==MODE else None


def validate_action_profile(profile):
    mode=profile.get('permission_mode') or 'Native ERP User'
    if mode not in ('Native ERP User',MODE):_deny('Choose a supported execution Permission Mode')
    if mode!=MODE:return
    if not profile.company or not profile.get('permission_bridge'):
        _deny('Mirrored ERP Roles requires a Company and Permission Bridge')
    setup=frappe.get_doc(BRIDGE,profile.permission_bridge)
    if setup.company!=profile.company:_deny('Action Profile and Permission Bridge Companies must match')
    if not setup.enabled or not setup.allow_doctype_actions:
        _deny('Enable this Company Permission Bridge for DocType Actions before selecting it')


def action_context(run,source,profile,session):
    config=configuration(run)
    if config is None:return None
    if (not profile.active or not session.active or profile.employee!=session.employee
            or not session.employee or session.terminal_user!=frappe.session.user):
        _deny('The operator session identity changed; scan your operator QR again')
    if session.expires_on and get_datetime(session.expires_on)<=now_datetime():
        _deny('Operator session expired; scan your operator QR again')
    setup=frappe.get_doc(BRIDGE,config.get('permission_bridge'))
    company=source.get('company')
    if not setup.enabled or not setup.allow_doctype_actions or not company or setup.company!=company or config.get('company')!=company:
        _deny('This source, Company or Permission Bridge is not enabled for mirrored posting')
    # User Permissions on Company remain an additional upper bound. Employee
    # audit-link filters are not copied from the terminal to the private worker.
    companies=frappe.permissions.get_allowed_docs_for_doctype(
        frappe.permissions.get_user_permissions(session.terminal_user).get('Company',[]),run.target_doctype)
    if companies and company not in companies:_deny('Company is outside this terminal user\'s permitted Companies')
    user=frappe.get_doc('User',setup.execution_user)
    if not user.enabled or user.user_type!='System User' or user.name in ('Administrator','Guest',session.terminal_user):
        _deny('The private bridge execution user is unavailable')
    context=dict(company=company,operation=source.get('operation'),workstation=source.get('workstation'),responsibility=source.get('responsible_role'))
    assignments=profile.get('erp_bridge_roles') or []
    names={r.erp_role for r in assignments if r.erp_role}
    active={name for name in names if not frappe.get_doc('Role',name).disabled}
    roles=model.selected_roles(assignments,context,active,getdate())
    if not roles:_deny('No active mirrored ERP Role assignment covers this Company and operation')
    # Automatic roles have their native meaning for this authenticated terminal;
    # no automatic/Administrator role can be selected as a bridge assignment.
    implicit=set(frappe.get_roles(session.terminal_user)) & {'All','Desk User'}
    actor=dict(profile=profile,session=session,setup=setup,source=source,run=run,configuration=config,
        roles=sorted(set(roles)|implicit),context=context,terminal_user=session.terminal_user)
    actor['target']=(frappe.get_doc(run.target_doctype,run.target_name) if run.target_name else frappe._dict(owner=session.terminal_user,company=company))
    check(actor,run.target_doctype,'read',doc=actor['target'])
    return actor


def check(actor,doctype,action,doc=None,fields=(),*,permission_meta=None):
    """Native effective metadata supplies the role rights; adapters bind records."""
    meta=permission_meta or frappe.get_meta(doctype)
    owner=bool(doc and doc.get('owner')==actor['terminal_user'])
    if action=='submit' and not meta.is_submittable:_deny('The target DocType is not submittable')
    if not model.allowed(meta.permissions,actor['roles'],action,is_owner=owner):
        _deny('Mirrored ERP roles do not permit '+action.title()+' on '+doctype)
    if doc and doc.get('company') and doc.company!=actor['context']['company']:
        _deny('The target belongs to another Company')
    for fieldname in fields:
        field=frappe.get_meta(doctype).get_field(fieldname)
        if not field or not model.field_allowed(meta.permissions,actor['roles'],field,action,is_owner=owner):
            _deny('Mirrored ERP roles do not permit '+action.title()+' for field '+str(fieldname))


def assert_mapping(actor,action):
    config=actor['configuration'];meta=frappe.get_meta(actor['run'].target_doctype)
    parent=[r['fieldname'] for r in config.get('parent') or []]
    tables=[r['table_fieldname'] for r in config.get('tables') or []]
    check(actor,meta.name,action,doc=actor['target'],fields=parent+tables)
    for column in config.get('columns') or []:
        child=meta.get_field(column['table_fieldname'])
        if not child:_deny('Mapped child table metadata changed')
        check(actor,child.options,action,doc=actor['target'],fields=[column['fieldname']],permission_meta=meta)


def authorization_hash(actor):
    config=actor['configuration'];meta=frappe.get_meta(actor['run'].target_doctype)
    permission_rows=[{k:r.get(k) for k in ('role','permlevel','if_owner',*sorted(model.ACTIONS))} for r in meta.permissions]
    return model.fingerprint(dict(bridge=actor['setup'].name,bridge_modified=actor['setup'].modified,
        execution_user=actor['setup'].execution_user,roles=actor['roles'],context=actor['context'],
        configuration=config,permissions=permission_rows,terminal=actor['terminal_user'],employee=actor['profile'].employee,
        source=dict(doctype=actor['source'].doctype,name=actor['source'].name,modified=actor['source'].get('modified'))))


@contextmanager
def use_context(actor):
    marker=_CONTEXT.set(actor)
    try:yield actor
    finally:_CONTEXT.reset(marker)


def current():return _CONTEXT.get()


def link_readable(actor,doctype,name,operator_supplied=True):
    # A Link selection is authorized separately from the destination itself.
    from cfg_kanban.services.doctype_actions import HARD_DENIED_TARGETS,HARD_DENIED_MODULES
    meta=frappe.get_meta(doctype)
    if doctype=='Company':return name==actor['context']['company']
    if doctype in HARD_DENIED_TARGETS or meta.module in HARD_DENIED_MODULES:
        # Company is the exact approved context, never a general master browse.
        if doctype=='Employee' and not operator_supplied:
            return name in {actor['profile'].employee,actor['run'].operator_employee,actor['source'].get('assigned_employee')}
        return False
    doc=frappe.get_doc(doctype,name)
    if doc.get('company') and doc.company!=actor['context']['company']:return False
    if not model.allowed(meta.permissions,actor['roles'],'read',is_owner=doc.get('owner')==actor['terminal_user']):return False
    if not frappe.has_permission(doctype,ptype='read',doc=doc,user=actor['setup'].execution_user):return False
    return True
