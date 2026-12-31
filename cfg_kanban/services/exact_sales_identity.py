"""Carry exact order identity through the existing immutable HUT quantity ledger."""
import frappe
from frappe.utils import flt
from cfg_kanban.services.order_to_make_model import EXACT, REQUEST

HU='CFG Kanban Handling Unit'


def installed():
    check=getattr(frappe.db,'has_column',None)
    return bool(callable(check) and check(HU,'exact_sales_claim'))


def _claim(name):
    return frappe.db.get_value(HU,name,'exact_sales_claim') if name and installed() else None


def claim_for_work_order(work_order):
    if not installed():
        return None
    cycle=frappe.db.get_value('Work Order',work_order,'cfg_kanban_cycle') if work_order else None
    if not cycle or frappe.db.get_value('CFG Kanban Cycle',cycle,'production_policy')!=EXACT:
        return None
    demand=frappe.db.get_value('CFG Kanban Cycle',cycle,'sales_demand')
    return frappe.db.get_value('CFG Kanban Demand',demand,'source_claim')


def propagate(source,destination,deltas,reference_doctype,reference_name):
    # Older sites must migrate metadata before enabling this opt-in policy.
    if not getattr(frappe.db,'has_column',lambda *a:False)(HU,'exact_sales_claim') or not destination:
        return
    incoming=_claim(source)
    target=frappe.db.get_value(HU,destination,['exact_sales_claim','current_qty','item_code'],as_dict=True)
    if not target or not flt(deltas.get('destination_qty_delta'))>0:
        return
    if not source and reference_doctype=='Stock Entry':
        incoming=claim_for_entry(reference_name,target.item_code)
    if not incoming and not target.exact_sales_claim:
        return
    if target.exact_sales_claim and incoming!=target.exact_sales_claim:
        frappe.throw('Exact sales stock cannot mix with another order or unallocated stock')
    if incoming and not target.exact_sales_claim:
        if flt(target.current_qty)>0.000001:
            frappe.throw('Exact sales stock needs an empty compatible destination; existing stock cannot substitute')
        frappe.db.set_value(HU,destination,'exact_sales_claim',incoming,update_modified=False)


def certification_inputs(run):
    """Check early pending declarations as well as bound ERP sources."""
    if not installed():
        return None
    from cfg_kanban.services.certificate_inputs import inputs
    identities=[]
    for row in inputs(run):
        claim=None
        if row.source_declaration:
            order=frappe.db.get_value('CFG Kanban Output Declaration',row.source_declaration,'work_order')
            claim=claim_for_work_order(order)
        elif row.bound_handling_unit or row.source_handling_unit:
            claim=_claim(row.bound_handling_unit or row.source_handling_unit)
        identities.append(claim)
    exact={value for value in identities if value}
    if exact and (len(exact)!=1 or any(not value for value in identities)):
        frappe.throw('Certification must keep exact sales order material separate from other orders and general stock')
    return next(iter(exact),None)


def certification_destination(run,destination):
    if not installed():
        return
    incoming=certification_inputs(run)
    if destination:
        current=frappe.db.get_value(HU,destination,['exact_sales_claim','current_qty'],as_dict=True)
        if current and ((current.exact_sales_claim or incoming) and current.exact_sales_claim!=incoming):
            frappe.throw('Certification output belongs to another order; use its compatible exact destination')


def dispatch_fields(manifest,line):
    if not line.get('handling_unit'):
        return {}
    claim=_claim(line.handling_unit)
    if not claim:
        return {}
    name=frappe.db.get_value('CFG Kanban B2B Order Line',{'claim_key':claim},'parent')
    if not name:
        frappe.throw('Exact source claim is missing; reconcile tag genealogy')
    request=frappe.get_doc(REQUEST,name)
    row=next(r for r in request.items if r.claim_key==claim)
    policy=frappe.parse_json(request.policy_snapshot or '{}')
    if (request.status in ('Cancelled','Needs Reconciliation') or not request.sales_order or not request.purchase_order
            or manifest.source_company!=request.manufacturing_company or manifest.destination_company!=request.company
            or manifest.internal_customer!=policy.get('internal_customer') or manifest.internal_supplier!=policy.get('internal_supplier')
            or manifest.source_warehouse!=policy.get('manufacturing_warehouse')
            or manifest.destination_warehouse!=policy.get('receiving_warehouse') or line.item_code!=row.item_code
            or manifest.selling_price_list!=policy.get('price_list') or manifest.buying_price_list!=policy.get('price_list')):
        frappe.throw('Exact order stock can dispatch only through its approved intercompany Company/party/warehouse route')
    if frappe.db.get_value('Sales Order',request.sales_order,'docstatus')!=1 or frappe.db.get_value('Purchase Order',request.purchase_order,'docstatus')!=1:
        frappe.throw('Original intercompany SO and PO must remain submitted')
    return dict(against_sales_order=request.sales_order,so_detail=row.sales_order_item,
        purchase_order=request.purchase_order,purchase_order_item=row.purchase_order_item)


def validate_tag(doc,method=None):
    if not installed():
        return
    before=doc.get_doc_before_save() if not doc.is_new() else None
    if before:
        if doc.get('exact_sales_claim')!=before.get('exact_sales_claim'):
            frappe.throw('Exact sales lineage is immutable; reconcile through its native stock/genealogy workflow')
        return
    expected=None
    if doc.get('origin_reference_doctype')=='Stock Entry' and doc.get('origin_reference_name'):
        origin=frappe.get_doc('Stock Entry',doc.origin_reference_name)
        if origin.docstatus==1:
            expected=claim_for_entry(origin.name,doc.item_code)
    if doc.get('parent_handling_unit'):
        expected=_claim(doc.parent_handling_unit)
    if doc.get('exact_sales_claim') and doc.exact_sales_claim!=expected:
        frappe.throw('Exact sales tag identity must come from its authoritative Manufacture or parent tag')
    doc.exact_sales_claim=expected


def validate_previews(previews):
    if not installed():
        return
    values=[]
    for source in previews:
        declaration=source.get('declaration')
        values.append(claim_for_work_order(declaration.work_order) if declaration else
            _claim(source['unit'].name) if source.get('unit') else None)
    exact={v for v in values if v}
    if exact and (len(exact)!=1 or any(not v for v in values)):
        frappe.throw('Keep exact sales order certification sources separate before claiming material')


def committed_rate(manifest,row,mode):
    fields=dispatch_fields(manifest,row)
    if not fields:
        return None
    kind='Sales Order Item' if mode=='selling' else 'Purchase Order Item'
    detail=fields['so_detail'] if mode=='selling' else fields['purchase_order_item']
    return frappe.db.get_value(kind,detail,'rate')


def claim_for_entry(name,item_code):
    entry=frappe.get_doc('Stock Entry',name)
    if entry.purpose=='Manufacture' and entry.work_order:
        produced=frappe.db.get_value('Work Order',entry.work_order,'production_item')
        return claim_for_work_order(entry.work_order) if produced==item_code else None
    if entry.purpose!='Repack':
        return None
    trace=frappe.db.get_value('CFG Kanban Material Trace',{'stock_entry':name},'name')
    if not trace:
        return None
    rows=frappe.get_all('CFG Kanban Material Trace Line',filters={'parent':trace,'direction':'Input',
        'status':['in',['Reserved','Confirmed']]},fields=['handling_unit','item_code'],limit_page_length=0)
    pairs=[(row.item_code,_claim(row.handling_unit)) for row in rows]
    exact={claim for item,claim in pairs if claim}
    matching=[claim for item,claim in pairs if item==item_code]
    if exact and (len(exact)!=1 or not matching or any(not claim for claim in matching)):
        frappe.throw('Exact sales Repack must retain its ordered Item and one exact source identity')
    return next(iter(exact),None)
