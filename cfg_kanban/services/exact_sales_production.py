"""Source-line exact production without Batch tracking or stock substitution."""
import contextlib
from contextvars import ContextVar
from functools import wraps
import frappe
from frappe.utils import flt, now_datetime
from cfg_kanban.services.idempotency import canonical_key, insert_once
from cfg_kanban.services.order_to_make_access import require_native, require_company
from cfg_kanban.services.order_to_make_model import EXACT, REQUEST, stock_quantity

WRITING=ContextVar('cfg_exact_sales_writing',default=False)


@contextlib.contextmanager
def trusted():
    mark=WRITING.set(True)
    try:
        yield
    finally:
        WRITING.reset(mark)


def demand_action(function):
    @wraps(function)
    def call(*args,**kwargs):
        with trusted():
            return function(*args,**kwargs)
    return call


def source_line(order,item):
    if order.get('cfg_b2b_origin')!='Manufacturer Target' or not order.get('cfg_b2b_request'):
        frappe.throw('Sales Order Exact Quantity requires its approved back-to-back source-line claim')
    require_native(order,'read')
    request=frappe.get_doc(REQUEST,order.cfg_b2b_request)
    if request.sales_order!=order.name or request.manufacturing_company!=order.company or request.status in ('Cancelled','Needs Reconciliation'):
        frappe.throw('Manufacturer Sales Order no longer owns an active exact source claim')
    matches=[r for r in request.items if r.source_line==item.get('cfg_b2b_source_line')]
    if len(matches)!=1 or matches[0].sales_order_item!=item.name:
        frappe.throw('Sales Order Item does not match its exact source-line claim')
    line=matches[0]
    if line.item_code!=item.item_code or abs(flt(line.qty)-stock_quantity(item))>0.000001:
        frappe.throw('Manufacturer SO quantity/Item changed; reconcile the source claim')
    return request,line


def master_for(order,item):
    request,line=source_line(order,item)
    master=frappe.get_doc('CFG Kanban Master',line.production_master)
    saved=frappe.parse_json(request.policy_snapshot or '{}')
    binding=next((r for r in saved.get('items',[]) if r['item_code']==line.item_code),None)
    if not binding or binding.get('bom')!=master.bom:
        frappe.throw('Exact production BOM changed from its approved order snapshot; reconcile')
    if (master.company!=order.company or master.control_type!='Production' or not master.active
            or not master.enable_sales_order_trigger or master.production_policy!=EXACT
            or master.item_code!=item.item_code or master.stock_uom!=item.stock_uom
            or master.destination_warehouse!=item.warehouse or master.demand_scope!='Customer'
            or master.demand_scope_value!=order.customer):
        frappe.throw('Pinned exact-production Master no longer matches Company/Item/Customer/warehouse')
    return master


def evaluate(order,item,master):
    request,line=source_line(order,item)
    if master.name!=line.production_master:
        frappe.throw('Exact source claim cannot change its Production Master')
    existing=frappe.db.get_value('CFG Kanban Demand',{'source_claim':line.claim_key},'name')
    if existing:
        demand=frappe.get_doc('CFG Kanban Demand',existing)
        if demand.kanban_master!=master.name or demand.sales_order_item_row!=item.name:
            frappe.throw('Source line already owns another Demand; reconcile')
        return dict(demand=demand.name,status=demand.status,created=False)
    values=dict(doctype='CFG Kanban Demand',company=order.company,b2b_order=request.name,
        source_claim=line.claim_key,demand_type=EXACT,production_policy=EXACT,
        sales_order=order.name,sales_order_item_row=item.name,customer=order.customer,
        kanban_master=master.name,item_code=item.item_code,destination_warehouse=master.destination_warehouse,
        sales_order_qty=item.qty,delivered_qty=item.delivered_qty,outstanding_qty=line.qty,
        maximum_authorized_qty=line.qty,recommended_qty=line.qty,net_shortage_qty=line.qty,
        recommended_card_count=0,kanban_qty=0,effective_tolerance_pct=0,
        threshold_source='Exact source Sales Order line',status='Waiting Approval',
        delivery_date=item.delivery_date,evaluated_on=now_datetime(),
        notes='Non-Batch exact source quantity; existing stock, extra output and cross-order pooling prohibited.')
    with trusted():
        demand,created=insert_once(frappe.get_doc(values),canonical_key('exact-sales-demand',line.claim_key),ignore_permissions=True)
    return dict(demand=demand.name,status=demand.status,created=created)


def validate_release(demand):
    require_company(demand.company,'CFG Kanban Demand')
    order=frappe.get_doc('Sales Order',demand.sales_order);require_native(order)
    if order.docstatus!=1 or order.status in ('Closed','Cancelled','On Hold'):
        frappe.throw('Release requires the original submitted open Sales Order')
    item=next((r for r in order.items if r.name==demand.sales_order_item_row),None)
    if not item:
        frappe.throw('Exact Sales Order Item is missing')
    master=master_for(order,item)
    request,line=source_line(order,item)
    from cfg_kanban.services.order_to_make import _policy_value, configuration
    from cfg_kanban.services.order_to_make_model import POLICY, packed
    policy=configuration(frappe.get_doc(POLICY,request.policy))
    if packed(_policy_value(policy))!=request.policy_snapshot:
        frappe.throw('Approved order policy changed; reconcile before production release')
    if demand.source_claim!=line.claim_key or abs(flt(demand.recommended_qty)-flt(line.qty))>0.000001:
        frappe.throw('Exact production Demand differs from its approved source quantity')
    from cfg_kanban.services.trace_policy import effective_trace_policy
    if effective_trace_policy(master.item_code,master.company).get('production_output_tag_policy')!='Required Physical Tag':
        frappe.throw('Exact non-Batch production requires Required Physical Tag on its Item/Company Production Output trace policy')
    return order


def posted_qty(cycle,exclude=None):
    return flt(frappe.db.sql("""select coalesce(sum(sed.transfer_qty),0)
        from `tabStock Entry Detail` sed inner join `tabStock Entry` se on se.name=sed.parent
        inner join `tabWork Order` wo on wo.name=se.work_order
        where se.docstatus=1 and se.purpose='Manufacture'
          and (wo.name=%s or (wo.cfg_sales_order=%s and wo.cfg_sales_order_item_row=%s))
          and sed.item_code=%s and ifnull(sed.t_warehouse,'')!='' and se.name!=%s""",
        (cycle.work_order,cycle.get('sales_order') or '__no_exact_order__',
         cycle.get('sales_order_item_row') or '__no_exact_line__',cycle.item_code,exclude or ''))[0][0])


def validate_manufacture(doc,cycle):
    if cycle.get('production_policy')!=EXACT:
        return
    frappe.db.sql('select name from `tabCFG Kanban Cycle` where name=%s for update',cycle.name)
    demand=frappe.get_doc('CFG Kanban Demand',cycle.sales_demand)
    if demand.status!='Released' or doc.work_order!=cycle.work_order:
        frappe.throw('Manufacture must settle its original released exact Work Order')
    rows=[r for r in doc.items if r.t_warehouse and r.item_code==cycle.item_code]
    unexpected=[r for r in doc.items if r.t_warehouse and r.item_code!=cycle.item_code and not r.get('is_scrap_item')]
    if unexpected or not rows or any(r.t_warehouse!=cycle.destination_warehouse or r.batch_no for r in rows):
        frappe.throw('Exact Manufacture output must use the ordered non-Batch Item and approved FG Warehouse')
    qty=sum(flt(r.transfer_qty) for r in rows)
    if qty<=0 or posted_qty(cycle,doc.name)+qty>flt(demand.maximum_authorized_qty)+0.000001:
        frappe.throw('Cumulative Manufacture exceeds the exact authorized source quantity')


def update_output(cycle):
    if cycle.get('production_policy')!=EXACT:
        return
    quantity=posted_qty(cycle)
    frappe.db.set_value('CFG Kanban Demand',cycle.sales_demand,
        dict(actual_accepted_qty=quantity,excess_qty=0,excess_acceptance_status='Not Applicable'))
    cycle.db_set('actual_good_qty',quantity)


def owner_cycle(doc):
    if doc.get('purpose')!='Manufacture' or not doc.get('work_order'):
        return None
    name=frappe.db.get_value('Work Order',doc.work_order,'cfg_kanban_cycle')
    if name and frappe.db.get_value('CFG Kanban Cycle',name,'production_policy')==EXACT:
        return frappe.get_doc('CFG Kanban Cycle',name)
    return None


def protect_demand(doc):
    before=doc.get_doc_before_save() if not doc.is_new() else None
    if doc.get('production_policy')!=EXACT and (not before or before.get('production_policy')!=EXACT):
        return
    fields=('company','production_policy','b2b_order','source_claim','sales_order','sales_order_item_row',
        'kanban_master','item_code','destination_warehouse','recommended_qty','maximum_authorized_qty',
        'outstanding_qty','status','signal','cycle','actual_accepted_qty','approved_on','approved_by')
    if not WRITING.get() and (not before or any(doc.get(key)!=before.get(key) for key in fields)):
        frappe.throw('Exact sales Demand facts are controlled; use manufacturing approval or reconciliation',frappe.PermissionError)
    if before and any(doc.get(key)!=before.get(key) for key in fields[:12]):
        frappe.throw('Exact source quantity and Demand binding are immutable')


def protect_cycle(doc):
    before=doc.get_doc_before_save() if not doc.is_new() else None
    if doc.get('production_policy')!=EXACT and (not before or before.get('production_policy')!=EXACT):
        return
    if not before and not WRITING.get():
        frappe.throw('Exact sales Cycles are created only by authorized Demand release',frappe.PermissionError)
    if before and any(doc.get(key)!=before.get(key) for key in ('production_policy','sales_demand','sales_order',
            'sales_order_item_row','planned_qty','kanban_master','item_code','stock_uom','company')):
        frappe.throw('Exact Cycle source/quantity snapshot is immutable')


def protect_work_order(doc,method=None):
    before=doc.get_doc_before_save() if not doc.is_new() else None
    name=before.get('cfg_kanban_cycle') if before else None
    if name and frappe.db.get_value('CFG Kanban Cycle',name,'production_policy')==EXACT:
        if any(doc.get(key)!=before.get(key) for key in ('cfg_kanban_cycle','cfg_sales_order',
                'cfg_sales_order_item_row','sales_order','sales_order_item')):
            frappe.throw('Exact Work Order source links are controlled; use production reconciliation')
