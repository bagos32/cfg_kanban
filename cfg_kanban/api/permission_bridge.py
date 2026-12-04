"""Bridge administration and mapped Link selection; no generic ERP write API."""
import json
import frappe
from frappe.utils import cint,getdate
from cfg_kanban.services import permission_bridge as bridge
from cfg_kanban.services import permission_bridge_model as model


@frappe.whitelist()
def inspect_permissions(operator_profile,company,target_doctype,workstation=None,operation=None,responsibility=None):
    frappe.only_for('System Manager')
    profile=frappe.get_doc('CFG Kanban Operator Profile',operator_profile)
    context=dict(company=company,workstation=workstation,operation=operation,responsibility=responsibility)
    assignments=profile.get('erp_bridge_roles') or []
    active={r.erp_role for r in assignments if not frappe.get_doc('Role',r.erp_role).disabled}
    selected=model.selected_roles(assignments,context,active,getdate())
    roles=selected+['All','Desk User'] if selected and profile.active else []
    meta=frappe.get_meta(target_doctype)
    read=[f.fieldname for f in meta.fields if model.field_allowed(meta.permissions,roles,f,'read')]
    write=[f.fieldname for f in meta.fields if model.field_allowed(meta.permissions,roles,f,'write')]
    from cfg_kanban.services.doctype_actions import HARD_DENIED_TARGETS,HARD_DENIED_MODULES,PILOT_TARGETS
    supported=target_doctype in PILOT_TARGETS or (target_doctype not in HARD_DENIED_TARGETS and meta.module not in HARD_DENIED_MODULES and not meta.istable and not meta.issingle and not meta.get('is_virtual'))
    from cfg_kanban.services.driver_bridge_policy import READ_TYPES
    return dict(driver_route_supported=target_doctype in READ_TYPES, operator_profile=profile.name,employee=profile.employee,company=company,roles=roles,
        permissions={a:bool(model.allowed(meta.permissions,roles,a) and (a!='submit' or meta.is_submittable) and (a!='import' or meta.get('allow_import'))) for a in sorted(model.ACTIONS)},
        readable_fields=read,writable_fields=write,generic_target_supported=supported,
        message='Role definition preview only. Enabled target policy, mapped fields, ownership, Company and source/action checks still apply.')


@frappe.whitelist()
def search_link(doctype,txt,searchfield,start,page_len,filters):
    del searchfield,page_len
    values=json.loads(filters) if isinstance(filters,str) else filters or {}
    from cfg_kanban.services.doctype_action_runs import authorize_run_actor
    from cfg_kanban.services.permission_bridge_actions import link_options,requested
    run=frappe.get_doc('CFG Kanban DocType Action Run',values.get('run_name'))
    source,profile,session=authorize_run_actor(run,values.get('operator_session_token'))
    if not requested(run):bridge._deny('This Action Run uses native ERP permissions')
    # DocType is derived again from the pinned field mapping, never trusted here.
    config=bridge.configuration(run)
    parent=frappe.get_meta(run.target_doctype)
    table=values.get('table_field')
    meta=frappe.get_meta(parent.get_field(table).options) if table and parent.get_field(table) else parent
    field=meta.get_field(values.get('fieldname'))
    if not field or field.options!=doctype:bridge._deny('Link target differs from the pinned field')
    return link_options(run,source,profile,session,values.get('fieldname'),table,txt,cint(start))
