"""Denial-only masks inside the fixed private Supervisor worker."""
import frappe
from cfg_kanban.services import supervisor_bridge as bridge

READ_TYPES = frozenset((bridge.SIGNAL, bridge.MASTER, bridge.CYCLE, 'Company', 'Item', 'Warehouse', 'BOM',
    'Work Order', 'Job Card', 'Material Request', 'Purchase Order', 'Supplier', 'Stock Entry', 'Batch',
    'CFG Kanban Card', 'CFG Kanban Process Execution', 'CFG Kanban Process Task', 'CFG Kanban Task',
    'CFG Kanban Movement Manifest', 'CFG Kanban Handling Unit', 'CFG Kanban Withdrawal Allocation',
    'CFG Process Certificate Run', 'CFG Kanban Production Cancellation', 'CFG Kanban Production Short Close'))
SETUP_TYPES = frozenset(('User', 'Role', 'Role Profile', 'User Permission', 'DocType', 'DocPerm',
    'Custom DocPerm', 'Custom Field', 'Property Setter', 'Client Script', 'Server Script',
    'CFG Kanban Settings', bridge.BRIDGE, 'CFG Kanban Operator Profile', 'CFG Kanban Mobile Settings'))

INTERNAL = frozenset(('CFG Kanban Stock Tag Quantity Ledger', 'CFG Kanban Handling Unit Quantity Ledger',
    'CFG Kanban WIP Ledger', bridge.JOB, 'CFG Kanban Event', 'CFG ERP Command', 'CFG Kanban Exception',
    'Version', 'Comment', 'Communication', 'Activity Log', 'Error Log', 'Notification Log',
    'Stock Ledger Entry', 'GL Entry', 'Serial and Batch Bundle', 'Serial and Batch Entry',
    'Payment Ledger Entry', 'Repost Item Valuation', 'Repost Accounting Ledger'))


def _private(actor):
    return getattr(frappe.local, 'request', None) is None and frappe.session.user == actor['setup'].execution_user


def has_permission(doc, user=None, ptype=None, **kwargs):
    actor = bridge.ACTOR.get()
    if not actor:
        return None
    if not _private(actor):
        return False
    try:
        parent = frappe.get_meta(doc.parenttype) if doc.get('parenttype') else None
        bridge.require(actor, doc.doctype, ptype or 'read', doc,
            permission_meta=parent, check_executor=False)
    except frappe.PermissionError:
        return False
    return None


def query_conditions(doctype, user=None):
    actor = bridge.ACTOR.get()
    if not actor:
        return None
    if not _private(actor):
        return '1=0'
    meta = frappe.get_meta(doctype)
    if not bridge.model.allowed(meta.permissions, actor['roles'], 'read', is_owner=True):
        return '1=0'
    company = actor['context']['company']
    if not bridge._company_allowed(company, actor['session'].terminal_user, doctype):
        return '1=0'
    table = '`tab' + doctype + '`'
    clauses = []
    if not bridge.model.allowed(meta.permissions, actor['roles'], 'read'):
        clauses.append(table + '.`owner`=' + frappe.db.escape(actor['session'].terminal_user))
    if meta.get_field('company'):
        clauses.append(table + '.`company`=' + frappe.db.escape(company))
    if doctype == 'Company':
        clauses.append(table + '.`name`=' + frappe.db.escape(company))
    master = actor.get('master')
    if master and meta.get_field('kanban_master'):
        clauses.append(table + '.`kanban_master`=' + frappe.db.escape(master.name))
    if doctype == bridge.SIGNAL:
        clauses.append(table + '.`name`=' + frappe.db.escape(actor['source'].name))
    return ' and '.join(clauses) or None


def _transfer_projection(actor, doc, parent):
    """The existing initial release creates a readonly Manifest under its Cycle."""
    if parent != 'CFG Kanban Movement Manifest' or not doc.is_new():
        return False
    if actor['action'] != 'Approve Signal' or actor['master'].control_type != 'Transfer':
        bridge._deny('This Supervisor action cannot create a Transfer Manifest')
    if doc.doctype == parent:
        if (not doc.flags.ignore_permissions or doc.source_signal != actor['source'].name
                or doc.kanban_cycle != actor['source'].kanban_cycle
                or doc.logistics_route != actor['master'].logistics_route):
            bridge._deny('Transfer Manifest must be the exact system projection of this Signal')
    # Read-only operational projections follow Master/Cycle management authority;
    # they never grant Create on ERP Stock Entry, WO, MR or PO documents.
    bridge.require(actor, doc.doctype, 'read', doc, permission_meta=frappe.get_meta(parent))
    for field in frappe.get_meta(doc.doctype).fields:
        if field.fieldtype not in ('Section Break', 'Column Break', 'Tab Break', 'HTML', 'Button'):
            if doc.get(field.fieldname) not in (None, ''):
                bridge.require(actor, doc.doctype, 'read', doc, fields=(field.fieldname,),
                    permission_meta=frappe.get_meta(parent))
    return True


def validate_write(doc, method=None):
    actor = bridge.ACTOR.get()
    if not actor:
        return
    if not _private(actor):
        bridge._deny('Invalid Supervisor bridge execution context')
    if doc.doctype in SETUP_TYPES:
        bridge._deny('Supervisor actions cannot change users, permissions or setup')
    if doc.doctype == 'CFG ERP Command':
        bridge.internal_command(doc)
        return
    if doc.doctype in INTERNAL:
        return
    parent_name = doc.get('parenttype') or doc.doctype
    if _transfer_projection(actor, doc, parent_name):
        return
    parent = frappe.get_meta(parent_name)
    action = 'create' if doc.is_new() else 'write'
    if method == 'before_submit':
        action = 'submit'
    elif method == 'before_cancel':
        action = 'cancel'
    bridge.require(actor, doc.doctype, action, doc, permission_meta=parent)
    before = None if doc.is_new() else doc.get_doc_before_save()
    from cfg_kanban.services.driver_bridge_permissions import _unchecked_native_default
    for field in frappe.get_meta(doc.doctype).fields:
        if field.fieldtype in ('Section Break', 'Column Break', 'Tab Break', 'HTML', 'Button'):
            continue
        value = doc.get(field.fieldname)
        if value in (None, '') or (before and value == before.get(field.fieldname)):
            continue
        if not before and _unchecked_native_default(field, value):
            continue
        # Submit/Cancel authority does not grant higher-level field Write.
        bridge.require(actor, doc.doctype, 'create' if doc.is_new() else 'write', doc,
            fields=(field.fieldname,), permission_meta=parent)


for _doctype in READ_TYPES:
    globals()['query_' + _doctype.lower().replace(' ', '_')] = (
        lambda doctype: lambda user=None: query_conditions(doctype, user))(_doctype)
