"""A mobile-channel matrix, intersected with existing Kanban/bridge permissions.

It never grants a business role, Desk access, production or ERP receiving authority.
"""
import frappe
from frappe.utils import cint

PANELS=('My Tasks','Logistics','Driver Route','Receive Stock')


def grant(profile,company,panel):
    if not cint(profile.get('mobile_enabled')) or panel not in PANELS:return None
    return next((r for r in profile.get('mobile_access')or[] if r.company==company and r.panel==panel and cint(r.get('view_enabled'))),None)


def can_operate(profile,company,panel):
    row=grant(profile,company,panel)
    return bool(row and cint(row.get('operate_enabled')))


def validate_profile(doc):
    from cfg_kanban.services.permission_bridge_model import fingerprint
    keys=('company','panel','view_enabled','operate_enabled','post_dispatch','receive_transfers','receive_supplier','post_receipts')
    def signature(value):return dict(notifications=cint(value.get('mobile_task_notifications')),enabled=cint(value.get('mobile_enabled')),default=value.get('mobile_default_panel')or'My Tasks',rows=[{k:(cint(r.get(k)) if k in ('view_enabled','operate_enabled','post_dispatch','receive_transfers','receive_supplier','post_receipts') else r.get(k)) for k in keys}for r in value.get('mobile_access')or[]])
    before=doc.get_doc_before_save()
    if fingerprint(signature(doc))!=fingerprint(signature(before or {})):frappe.only_for('System Manager')
    seen=set()
    for row in doc.get('mobile_access')or[]:
        if not row.company or row.panel not in PANELS:frappe.throw('Mobile access needs an explicit Company and a supported panel')
        key=(row.company,row.panel)
        if key in seen:frappe.throw('Use one Mobile Access row per Company and panel')
        seen.add(key)
        if row.operate_enabled and not row.view_enabled:frappe.throw('Enable View before Operate in Mobile Access')
        if row.post_dispatch and (row.panel!='Logistics' or not row.operate_enabled):frappe.throw('Post Outbound Dispatch requires Logistics View and Operate')
        if any(cint(row.get(k)) for k in ('receive_transfers','receive_supplier','post_receipts')) and row.panel!='Receive Stock':frappe.throw('Receiving switches belong only to Receive Stock')
        if row.panel=='Receive Stock' and row.view_enabled and not any(cint(row.get(k)) for k in ('receive_transfers','receive_supplier')):frappe.throw('Select Warehouse Transfers or Supplier Purchase Orders for Receive Stock')
        if row.get('post_receipts') and not row.operate_enabled:frappe.throw('Post Stock Receipts requires Receive Stock View and Operate')
    if doc.get('mobile_enabled') and not any(r.view_enabled for r in doc.get('mobile_access')or[]):frappe.throw('Select at least one Company/panel in Mobile Access before enabling Personal Mobile')
    if doc.get('mobile_default_panel')not in (None,'',*PANELS):frappe.throw('Select a supported default Mobile panel')
