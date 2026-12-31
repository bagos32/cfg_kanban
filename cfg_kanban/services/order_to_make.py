"""Durable seller SO -> internal PO -> manufacturer SO, with native ERP authority.

Private worker stages use the existing ERP Command gateway. No stock, invoice,
WO or Employee permission is granted by this ordering service.
"""
import contextlib
from contextvars import ContextVar
import json

import frappe
from frappe.utils import add_to_date, cint, get_datetime, now_datetime, today

from cfg_kanban.services.idempotency import canonical_key, insert_once
from cfg_kanban.services.order_to_make_access import require_company, require_native
from cfg_kanban.services.order_to_make_model import (
    EXACT, MODE, POLICY, REQUEST, TERMINAL, packed, source_snapshot, stock_quantity, canonical_number,
)

INTERNAL = ContextVar('cfg_b2b_order_internal', default=None)
POLICY_FIELDS = ('source_company', 'manufacturing_company', 'internal_supplier', 'internal_customer',
    'execution_user', 'price_list', 'currency', 'buying_taxes', 'selling_taxes',
    'receiving_warehouse', 'manufacturing_warehouse', 'finance_approval_reference')
SYSTEM_SO = ('cfg_b2b_origin', 'cfg_b2b_request', 'cfg_b2b_status')


def _deny(message):
    frappe.throw(message, frappe.PermissionError)


@contextlib.contextmanager
def internal(name='*'):
    marker = INTERNAL.set(name)
    try:
        yield
    finally:
        INTERNAL.reset(marker)


def _save(doc):
    with internal(doc.name):
        doc.save(ignore_permissions=True)


def _policy_value(policy):
    return dict(revision=cint(policy.revision), **{k: policy.get(k) for k in POLICY_FIELDS},
        items=[dict({k:r.get(k) for k in ('item_code', 'manufacturing_item', 'stock_uom', 'production_master')},
                    bom=frappe.db.get_value('CFG Kanban Master',r.production_master,'bom'))
               for r in policy.items])


def validate_policy(policy):
    if policy.source_company == policy.manufacturing_company:
        frappe.throw('Intercompany ordering requires two different Companies')
    seen = set()
    for row in policy.items:
        if row.item_code in seen:
            frappe.throw('An Item can have only one mapping in this policy')
        seen.add(row.item_code)
        if row.item_code != row.manufacturing_item:
            frappe.throw('The v15 pilot requires the same Item on both sides; different Items require an approved physical conversion')
    before = policy.get_doc_before_save() if not policy.is_new() else None
    previous = _policy_value(before) if before else None
    if previous:
        previous.pop('revision', None)
    current = _policy_value(policy); current.pop('revision', None)
    changed = before and (previous != current or cint(before.enabled) != cint(policy.enabled)
                          or cint(before.finance_approved) != cint(policy.finance_approved))
    policy.revision = (cint(before.revision) + bool(changed)) if before else 1
    if cint(policy.enabled):
        configuration(policy)


def configuration(policy):
    if not cint(policy.enabled) or not cint(policy.finance_approved):
        frappe.throw('Enable this route only after finance configuration and approval')
    missing = [k for k in POLICY_FIELDS if not policy.get(k)]
    if missing or not policy.items:
        frappe.throw('Complete approved finance/order configuration: '+', '.join(missing or ['items']))
    user = frappe.get_doc('User', policy.execution_user)
    roles = set(frappe.get_roles(user.name))
    if user.name in ('Administrator', 'Guest') or not user.enabled or roles.intersection({'Kanban Terminal', 'System Manager'}):
        _deny('Use a dedicated enabled non-Administrator ordering User, never a terminal or System Manager')
    up = frappe.permissions.get_user_permissions(user.name)
    for target in ('Sales Order', 'Purchase Order'):
        permitted = set(frappe.permissions.get_allowed_docs_for_doctype(up.get('Company', []), target))
        if not {policy.source_company, policy.manufacturing_company}.issubset(permitted):
            _deny('Execution User needs explicit Company User Permissions for both Companies on '+target)
    for doctype in ('Stock Entry', 'Work Order', 'Sales Invoice', 'Purchase Invoice', 'Delivery Note', 'Purchase Receipt'):
        if frappe.has_permission(doctype, 'create', user=user.name):
            _deny('Ordering execution User must not have '+doctype+' Create authority')
    for kind, name, represented, flag, transacting in (
        ('Supplier',policy.internal_supplier,policy.manufacturing_company,'is_internal_supplier',policy.source_company),
        ('Customer',policy.internal_customer,policy.source_company,'is_internal_customer',policy.manufacturing_company)):
        party=frappe.get_doc(kind,name);require_native(party,user=user.name)
        if party.get('disabled') or not party.get(flag) or party.represents_company != represented:
            frappe.throw(kind+' must be the approved internal party representing '+represented)
        if transacting not in {r.company for r in party.get('companies') or []}:
            frappe.throw(kind+' Allowed To Transact With must include '+transacting)
    price=frappe.get_doc('Price List',policy.price_list); require_native(price,user=user.name)
    if not price.enabled or not price.buying or not price.selling or price.currency != policy.currency:
        frappe.throw('Internal Price List must be enabled for Buying and Selling in the approved Currency')
    for company,warehouse,template,kind in (
        (policy.source_company,policy.receiving_warehouse,policy.buying_taxes,'Purchase Taxes and Charges Template'),
        (policy.manufacturing_company,policy.manufacturing_warehouse,policy.selling_taxes,'Sales Taxes and Charges Template')):
        require_company(company,'Sales Order',user.name);require_company(company,'Purchase Order',user.name)
        if frappe.db.get_value('Company',company,'default_currency') != policy.currency:
            frappe.throw('The v15 pilot requires both Company default currencies to match the approved internal Currency')
        wh=frappe.get_doc('Warehouse',warehouse); require_native(wh,user=user.name)
        tax=frappe.get_doc(kind,template); require_native(tax,user=user.name)
        if wh.company != company or wh.get('is_group') or wh.get('disabled') or tax.company != company or tax.get('disabled'):
            frappe.throw('Approved Warehouse and tax template must belong to '+company)
    for row in policy.items:
        item=frappe.get_doc('Item',row.item_code);require_native(item,user=user.name)
        if item.disabled or not item.is_stock_item or item.has_batch_no or item.has_serial_no or item.stock_uom != row.stock_uom:
            frappe.throw('Exact-quantity pilot requires a stock, non-Batch/non-Serial Item in its Stock UOM')
        master=frappe.get_doc('CFG Kanban Master',row.production_master);require_native(master,user=user.name)
        if (not master.active or master.control_type!='Production' or master.company!=policy.manufacturing_company
                or master.item_code!=row.item_code or master.stock_uom!=row.stock_uom
                or master.destination_warehouse!=policy.manufacturing_warehouse or master.production_policy!=EXACT
                or not master.enable_sales_order_trigger or master.demand_scope!='Customer'
                or master.demand_scope_value!=policy.internal_customer):
            frappe.throw('Policy requires the exact active Company/Item/Customer/warehouse Production Master with '+EXACT)
        bom=frappe.get_doc('BOM',master.bom);require_native(bom,user=user.name)
        if bom.docstatus!=1 or not bom.is_active or bom.company!=master.company or bom.item!=row.item_code or not bom.with_operations:
            frappe.throw('Production Master requires a matching submitted active BOM with operations')
    return policy


def validate_request(doc):
    if INTERNAL.get() not in ('*', doc.name):
        _deny('Back-to-back facts are system-maintained; use Retry or Reconcile')
    before=doc.get_doc_before_save() if not doc.is_new() else None
    if before:
        for key in ('company','manufacturing_company','source_sales_order','source_key','policy','source_snapshot','source_user'):
            if doc.get(key)!=before.get(key):
                frappe.throw('Back-to-back source snapshot is immutable: '+key)
        if before.policy_snapshot and doc.policy_snapshot!=before.policy_snapshot:
            frappe.throw('Approved order policy snapshot is immutable')
        old={r.claim_key:(r.source_line,r.item_code,r.stock_uom,r.qty,r.source_qty,r.source_uom,r.conversion_factor,str(r.delivery_date))
             for r in before.items}
        new={r.claim_key:(r.source_line,r.item_code,r.stock_uom,r.qty,r.source_qty,r.source_uom,r.conversion_factor,str(r.delivery_date))
             for r in doc.items}
        if old!=new:
            frappe.throw('Source-line claims and quantities are immutable')


def _routed(doc):
    return [r for r in doc.items if r.get('cfg_fulfilment_mode')==MODE]


def validate_sales_order(doc, method=None):
    before=doc.get_doc_before_save() if not doc.is_new() else None
    if not INTERNAL.get():
        for key in SYSTEM_SO:
            if (doc.get(key) or '') != ((before.get(key) or '') if before else ''):
                _deny('Back-to-back origin and status are system-maintained')
    if doc.get('cfg_b2b_origin')=='Manufacturer Target':
        return
    if not doc.get('cfg_fulfilment_mode'):
        doc.cfg_fulfilment_mode=frappe.db.get_value('Customer',doc.customer,'cfg_default_fulfilment_mode') or 'Stock'
    for row in doc.items:
        if not row.get('cfg_fulfilment_mode'):
            row.cfg_fulfilment_mode=doc.cfg_fulfilment_mode
    if before and before.docstatus==1 and (before.get('cfg_b2b_request') or before.get('cfg_b2b_policy') or _routed(before)):
        previous={r.name:r.get('cfg_fulfilment_mode') for r in before.items}
        if (doc.cfg_b2b_policy!=before.cfg_b2b_policy or doc.cfg_fulfilment_mode!=before.cfg_fulfilment_mode
                or any(previous.get(r.name)!=r.cfg_fulfilment_mode for r in doc.items)):
            frappe.throw('Submitted fulfilment modes and route are frozen; use amendment/reconciliation')
    rows=_routed(doc)
    if not rows:
        return
    require_company(doc.company,'Sales Order')
    if not doc.get('cfg_b2b_policy'):
        doc.cfg_b2b_policy=frappe.db.get_value('Customer',doc.customer,'cfg_b2b_policy')
    if not doc.cfg_b2b_policy:
        frappe.throw('Configure the Customer Company-bound Intercompany Order Policy for Order to Make')
    customer_policy=frappe.db.get_value('Customer',doc.customer,'cfg_b2b_policy')
    if doc.cfg_b2b_policy!=customer_policy and not (before and before.docstatus==1) and frappe.session.user!='Administrator' and 'System Manager' not in frappe.get_roles():
        _deny('Use the Intercompany Order Policy assigned by the Customer administrator')
    policy=frappe.get_doc(POLICY,doc.cfg_b2b_policy)
    if policy.source_company!=doc.company:
        _deny('Intercompany order policy belongs to a different seller Company')
    doc.cfg_manufacturing_company=policy.manufacturing_company
    mappings={r.item_code:r for r in policy.items}
    for row in rows:
        if row.item_code not in mappings or row.get('delivered_by_supplier') or stock_quantity(row)<=0:
            frappe.throw('Order-to-Make line requires an approved positive Item mapping without drop shipping: '+row.item_code)


def on_submit(doc, method=None):
    if doc.get('cfg_b2b_origin')=='Manufacturer Target' or not _routed(doc):
        return
    require_native(doc,'read')
    policy=frappe.get_doc(POLICY,doc.cfg_b2b_policy)
    rows=_routed(doc)
    source=source_snapshot(doc,rows)
    key=canonical_key('b2b-source',doc.company,doc.name,policy.name)
    existing=frappe.db.get_value(REQUEST,{'source_key':key},'name')
    if existing:
        _queue(existing)
        return
    predecessor=frappe.db.get_value(REQUEST,{'source_sales_order':doc.get('amended_from')},'name') if doc.get('amended_from') else None
    values=dict(doctype=REQUEST,company=doc.company,manufacturing_company=policy.manufacturing_company,
        source_sales_order=doc.name,source_key=key,policy=policy.name,source_user=frappe.session.user,
        source_snapshot=packed(source),predecessor=predecessor,
        status='Needs Reconciliation' if predecessor else 'Pending' if policy.enabled else 'Pending Setup',
        items=[dict(claim_key=canonical_key('b2b-line',doc.company,doc.name,r.name),source_line=r.name,
            item_code=r.item_code,stock_uom=r.stock_uom,source_qty=r.qty,source_uom=r.uom,
            conversion_factor=r.conversion_factor,qty=stock_quantity(r),
            delivery_date=r.get('delivery_date') or doc.get('delivery_date')) for r in rows])
    with internal():
        request,_=insert_once(frappe.get_doc(values),key,ignore_permissions=True)
    _status(request)
    if not predecessor and policy.enabled:
        _queue(request.name)


def _status(request):
    # Only safe status/opaque request identity is exposed on the seller SO.
    frappe.db.set_value('Sales Order',request.source_sales_order,
        dict(cfg_b2b_status=request.status,cfg_b2b_request=request.name),update_modified=False)
    if request.sales_order:
        frappe.db.set_value('Sales Order',request.sales_order,'cfg_b2b_status',request.status,update_modified=False)


def _queue(name):
    def enqueue():
        try:
            frappe.enqueue('cfg_kanban.services.order_to_make.execute',queue='short',
                enqueue_after_commit=False,job_name='cfg-b2b-'+name,request_name=name)
        except Exception:
            frappe.log_error(title='B2B queue unavailable '+name)
            # Original durable Pending request remains sweepable.
    frappe.db.after_commit.add(enqueue)


def _source(request):
    doc=frappe.get_doc('Sales Order',request.source_sales_order)
    if doc.docstatus!=1 or doc.status in ('Closed','Cancelled','On Hold'):
        frappe.throw('Source order is not submitted and open; reconcile before continuing')
    if packed(source_snapshot(doc,_routed(doc)))!=request.source_snapshot:
        frappe.throw('Source order changed from its frozen line/quantity/Company snapshot; reconcile')
    require_native(doc,'read')
    return doc


def execute(request_name):
    """Private queue entry. Never exposed as an HTTP ERP execution endpoint."""
    frappe.db.sql('select name from `tabCFG Kanban B2B Order` where name=%s for update',request_name)
    request=frappe.get_doc(REQUEST,request_name)
    if request.status in TERMINAL:
        return
    point='cfg_b2b_stage'; frappe.db.savepoint(point)
    original=frappe.session.user
    try:
        policy=configuration(frappe.get_doc(POLICY,request.policy))
        snapshot=packed(_policy_value(policy))
        if request.policy_snapshot and request.policy_snapshot!=snapshot:
            frappe.throw('Approved intercompany policy changed; reconcile this order instead of replaying it')
        frappe.set_user(policy.execution_user)
        with internal(request.name):
            _source(request)
            request.policy_snapshot=snapshot;request.policy_revision=policy.revision
            request.execution_user=policy.execution_user
            request.status='Running';request.last_error=None
            request.attempts=cint(request.attempts)+1;request.last_attempt_on=now_datetime()
            mappings={r.item_code:r for r in policy.items}
            for line in request.items:
                line.production_master=mappings[line.item_code].production_master
            _save(request)
            if request.target_snapshot:
                known=json.loads(request.target_snapshot)
                for kind,name,key in [('Purchase Order',request.purchase_order,'purchase'),('Sales Order',request.sales_order,'sales')]:
                    if not name or contract(frappe.get_doc(kind,name))!=known[key]:
                        frappe.throw('Existing target order changed; reconcile before continuing')
            purchase=_command(request,'Create B2B Purchase Order','Purchase Order')
            request.purchase_order=purchase.name;_save(request)
            sales=_command(request,'Create B2B Sales Order','Sales Order')
            request.sales_order=sales.name
            request.target_snapshot=packed(dict(purchase=contract(purchase),sales=contract(sales)))
            for line in request.items:
                line.purchase_order_item=next(r.name for r in purchase.items if r.cfg_b2b_source_line==line.source_line)
                line.sales_order_item=next(r.name for r in sales.items if r.cfg_b2b_source_line==line.source_line)
            _save(request)
            _demands(request,sales)
            _save(request);_status(request)
    except Exception as error:
        frappe.db.rollback(save_point=point)
        request=frappe.get_doc(REQUEST,request_name)
        policy=frappe.get_doc(POLICY,request.policy)
        request.attempts=cint(request.attempts)+1;request.last_attempt_on=now_datetime()
        request.status=('Pending Setup' if not policy.enabled or not policy.finance_approved else
            'Needs Reconciliation' if 'reconcile' in str(error).lower() else 'Failed')
        request.last_error=str(error)[:1800]
        request.next_attempt_on=add_to_date(now_datetime(),minutes=5,as_datetime=True)
        _save(request);_status(request)
        frappe.log_error(title='B2B order '+request.name)
    finally:
        frappe.set_user(original)


def _command(request,kind,target):
    from cfg_kanban.integrations.erp_gateway import execute_command
    key=canonical_key('b2b-command',request.name,kind)
    command,_=insert_once(frappe.get_doc(dict(doctype='CFG ERP Command',b2b_order=request.name,
        command_type=kind,target_doctype=target,status='Pending',request_payload=packed({'b2b_order':request.name}),
        requested_on=now_datetime(),created_by_system=1)),key,ignore_permissions=True)
    return execute_command(command.name)


def _demands(request,sales):
    from cfg_kanban.services.sales_demand import evaluate_sales_order
    point='cfg_b2b_demands';frappe.db.savepoint(point)
    try:
        evaluate_sales_order(sales)
        released=True
        for line in request.items:
            line.sales_demand=frappe.db.get_value('CFG Kanban Demand',{'source_claim':line.claim_key},'name')
            if not line.sales_demand:
                frappe.throw('Exact source-line Demand was not created')
            released=released and frappe.db.get_value('CFG Kanban Demand',line.sales_demand,'status')=='Released'
        request.status='Production Released' if released else 'Demand Waiting Approval'
        request.last_error=None
    except Exception as error:
        frappe.db.rollback(save_point=point)
        request.status='Demand Pending';request.last_error=str(error)[:1800]
        frappe.log_error(title='B2B demand '+request.name)


def sweep():
    if not frappe.db.exists('DocType',REQUEST):
        return
    policies=frappe.get_all(POLICY,filters={'enabled':1,'finance_approved':1},pluck='name',limit_page_length=0)
    if not policies:
        return
    for row in frappe.get_all(REQUEST,filters={'policy':['in',policies],
            'status':['in',['Pending','Pending Setup','Queued','Failed','Demand Pending']],
            'attempts':['<',3]},fields=['name','next_attempt_on'],order_by='creation asc',limit_page_length=20):
        if not row.next_attempt_on or get_datetime(row.next_attempt_on)<=now_datetime():
            _queue(row.name)


@frappe.whitelist(methods=['POST'])
def retry(request_name,reason):
    request=frappe.get_doc(REQUEST,request_name)
    source=frappe.get_doc('Sales Order',request.source_sales_order)
    require_native(source,'write')
    if not (reason or '').strip():
        frappe.throw('A retry reason is required')
    if request.status in TERMINAL:
        frappe.throw('This order needs controlled reconciliation before retry')
    request.resolution_reason=reason;request.attempts=0;request.next_attempt_on=None
    request.status='Queued';_save(request);_status(request)
    request.add_comment('Info','Ordering retry requested by '+frappe.session.user+': '+reason)
    _queue(request.name)
    return {'name':request.name,'status':'Queued'}


def on_change(doc,method=None):
    if INTERNAL.get():
        return
    rows=frappe.get_all(REQUEST,or_filters={'source_sales_order':doc.name,'sales_order':doc.name}
        if doc.doctype=='Sales Order' else {'purchase_order':doc.name},pluck='name',limit_page_length=0)
    for name in rows:
        request=frappe.get_doc(REQUEST,name)
        if doc.doctype=='Sales Order' and doc.name==request.source_sales_order and doc.docstatus==1:
            # Stock/delivery feedback is valid; contract drift is not.
            if doc.status not in ('Closed','Cancelled','On Hold') and packed(source_snapshot(doc,_routed(doc)))==request.source_snapshot:
                continue
        if doc.docstatus==1 and doc.status not in ('Closed','Cancelled','On Hold') and request.target_snapshot:
            key='sales' if doc.doctype=='Sales Order' else 'purchase'
            if json.loads(request.target_snapshot).get(key)==contract(doc):
                continue
        no_target=not request.purchase_order and not request.sales_order
        request.status='Cancelled' if doc.docstatus==2 and no_target else 'Needs Reconciliation'
        request.last_error='Source or target changed; review the exact linked documents before further automation'
        _save(request);_status(request)


@frappe.whitelist()
def defaults(customer,company):
    doc=frappe.get_doc('Customer',customer); require_native(doc)
    require_company(company,'Sales Order')
    policy=doc.get('cfg_b2b_policy')
    valid=policy and frappe.db.get_value(POLICY,policy,'source_company')==company
    return dict(mode=doc.get('cfg_default_fulfilment_mode') or 'Stock',policy=policy if valid else None)


def contract(doc):
    return dict(name=doc.name,company=doc.company,customer=doc.get('customer'),supplier=doc.get('supplier'),
        currency=doc.currency,price_list=doc.get('selling_price_list') or doc.get('buying_price_list'),
        taxes_and_charges=doc.taxes_and_charges,
        items=[dict(name=r.name,item_code=r.item_code,qty=canonical_number(r.qty),uom=r.uom,
            conversion_factor=canonical_number(r.conversion_factor),warehouse=r.warehouse,rate=canonical_number(r.rate),
            source=r.get('cfg_b2b_source_line'),purchase_order=r.get('purchase_order'),
            purchase_order_item=r.get('purchase_order_item'),
            date=str(r.get('delivery_date') or r.get('schedule_date') or '')) for r in doc.items],
        taxes=[{k:r.get(k) for k in ('charge_type','account_head','rate','row_id','cost_center')} for r in doc.taxes])


@frappe.whitelist(methods=['POST'])
def cancel_pending(request_name,reason):
    request=frappe.get_doc(REQUEST,request_name)
    source=frappe.get_doc('Sales Order',request.source_sales_order);require_native(source,'write')
    frappe.db.sql('select name from `tabCFG Kanban B2B Order` where name=%s for update',request.name)
    request.reload()
    if not (reason or '').strip() or request.purchase_order or request.sales_order:
        frappe.throw('A reason and no existing target documents are required; otherwise reconcile native commitments first')
    request.status='Cancelled';request.resolution_reason=reason;_save(request);_status(request)
    request.add_comment('Info','Pending automation cancelled by '+frappe.session.user+': '+reason)
    return dict(name=request.name,status=request.status)


@frappe.whitelist(methods=['POST'])
def reconcile_amendment(request_name,reason):
    """Resume only a new amended source after all predecessor commitments closed.

    Target drift after production never gets silently rebound by this action.
    """
    frappe.only_for(('Manufacturing Manager','System Manager'))
    frappe.db.sql('select name from `tabCFG Kanban B2B Order` where name=%s for update',request_name)
    request=frappe.get_doc(REQUEST,request_name)
    require_native(frappe.get_doc('Sales Order',request.source_sales_order),'write')
    if not request.predecessor or request.purchase_order or request.sales_order or not (reason or '').strip():
        frappe.throw('This action requires an unprocessed amended source, its predecessor and a reason')
    old=frappe.get_doc(REQUEST,request.predecessor)
    for kind,name in [('Sales Order',old.source_sales_order),('Purchase Order',old.purchase_order),('Sales Order',old.sales_order)]:
        if name:
            doc=frappe.get_doc(kind,name);require_native(doc,'read')
            if doc.docstatus!=2:
                frappe.throw('Cancel/amend and reconcile the original native commitments first: '+kind+' '+name)
    for demand in frappe.get_all('CFG Kanban Demand',filters={'b2b_order':old.name},fields=['name','cycle','status']):
        if demand.status not in ('Cancelled','No Action'):
            frappe.throw('Predecessor production Demand remains active; complete controlled production cancellation/reconciliation')
        if demand.cycle and frappe.db.exists('Work Order',{'cfg_kanban_cycle':demand.cycle,'docstatus':['<',2]}):
            frappe.throw('Predecessor Work Order remains active')
    request.status='Queued';request.resolution_reason=reason;_save(request);_status(request)
    request.add_comment('Info','Amendment reconciled by '+frappe.session.user+': '+reason)
    _queue(request.name)
    return dict(name=request.name,status=request.status)


def protect_native(doc,method=None):
    if INTERNAL.get():
        return
    before=doc.get_doc_before_save() if not doc.is_new() else None
    if doc.doctype=='Purchase Order' and (doc.get('cfg_b2b_request') or '') != ((before.get('cfg_b2b_request') or '') if before else ''):
        _deny('Back-to-back Purchase Order ownership is system-maintained')
    previous={r.name:r.get('cfg_b2b_source_line') for r in before.items} if before else {}
    for row in doc.items:
        if (row.get('cfg_b2b_source_line') or '') != (previous.get(row.name) or ''):
            _deny('Back-to-back native item lineage is system-maintained')


@frappe.whitelist()
def progress(request_name):
    request=frappe.get_doc(REQUEST,request_name)
    source=frappe.get_doc('Sales Order',request.source_sales_order)
    try:
        require_native(source,'read')
    except frappe.PermissionError:
        if not request.sales_order:
            raise
        require_native(frappe.get_doc('Sales Order',request.sales_order),'read')
    return dict(status=request.status,purchase_order=request.purchase_order,sales_order=request.sales_order,
        message='Finance/ordering administrator review required' if request.status in ('Failed','Pending Setup','Needs Reconciliation')
            else 'Production requires separate authorized approval; stock and invoices are not posted by order linking.')


@frappe.whitelist(methods=['POST'])
def resume_reconciled(request_name,reason):
    frappe.only_for(('Manufacturing Manager','System Manager'))
    frappe.db.sql('select name from `tabCFG Kanban B2B Order` where name=%s for update',request_name)
    request=frappe.get_doc(REQUEST,request_name)
    if request.status!='Needs Reconciliation' or not request.target_snapshot or not (reason or '').strip():
        frappe.throw('A retained target contract, reconciliation state and reason are required')
    require_native(frappe.get_doc('Sales Order',request.source_sales_order),'write')
    _source(request)
    policy=configuration(frappe.get_doc(POLICY,request.policy))
    if packed(_policy_value(policy))!=request.policy_snapshot:
        frappe.throw('Policy differs from the approved snapshot; retain the hold and reconcile commitments')
    known=json.loads(request.target_snapshot)
    for kind,name,key in [('Purchase Order',request.purchase_order,'purchase'),('Sales Order',request.sales_order,'sales')]:
        doc=frappe.get_doc(kind,name);require_native(doc,'write')
        if doc.docstatus!=1 or contract(doc)!=known[key]:
            frappe.throw('Restore/reconcile the original native contract first; this action cannot rewrite or replace it')
    request.status='Queued';request.resolution_reason=reason;request.attempts=0
    _save(request);_status(request)
    request.add_comment('Info','Original contracts verified by '+frappe.session.user+': '+reason)
    _queue(request.name)
    return dict(name=request.name,status=request.status)


def protect_customer(doc,method=None):
    before=doc.get_doc_before_save() if not doc.is_new() else None
    changed=((doc.get('cfg_default_fulfilment_mode') or 'Stock')!=((before.get('cfg_default_fulfilment_mode') or 'Stock') if before else 'Stock')
        or (doc.get('cfg_b2b_policy') or '')!=((before.get('cfg_b2b_policy') or '') if before else ''))
    # The new Stock default is harmless for ordinary newly created Customers.
    sensitive=doc.get('cfg_b2b_policy') or doc.get('cfg_default_fulfilment_mode') not in (None,'','Stock') or before
    if changed and sensitive and frappe.session.user!='Administrator' and 'System Manager' not in frappe.get_roles():
        _deny('Customer order-to-make defaults are administrator maintained')
