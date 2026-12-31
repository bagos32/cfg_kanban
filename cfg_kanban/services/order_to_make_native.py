"""Small v15 adapter. Native controllers own all order validation/submission.

Only validated, nonfinancial counterpart references use controlled feedback after
submission. This avoids the older native mapper's invoice-named header and its
incorrect reciprocal update target. No core override or stock posting.
"""
import frappe
from frappe.utils import getdate, today
from cfg_kanban.services.order_to_make_access import require_native
from cfg_kanban.services.order_to_make_model import POLICY, REQUEST, number


def actor(command,payload):
    from cfg_kanban.services.order_to_make import INTERNAL, configuration, _source
    name=command.get('b2b_order')
    if not name or payload.get('b2b_order')!=name or INTERNAL.get()!=name:
        frappe.throw('B2B native order creation requires its private locked request',frappe.PermissionError)
    request=frappe.get_doc(REQUEST,name)
    if request.status!='Running' or request.execution_user!=frappe.session.user:
        frappe.throw('B2B execution identity/state changed',frappe.PermissionError)
    policy=configuration(frappe.get_doc(POLICY,request.policy))
    _source(request)
    return request,policy


def _capabilities():
    for doctype,fields in {
        'Sales Order':('inter_company_order_reference','cfg_b2b_request','cfg_b2b_origin'),
        'Purchase Order':('inter_company_order_reference','cfg_b2b_request'),
        'Sales Order Item':('purchase_order','purchase_order_item','cfg_b2b_source_line'),
        'Purchase Order Item':('cfg_b2b_source_line',),
    }.items():
        meta=frappe.get_meta(doctype)
        if any(not meta.has_field(key) for key in fields):
            frappe.throw('Installed v15 '+doctype+' metadata is missing required order-link fields; keep the route disabled and migrate/review')


def price(policy,item,qty):
    if not frappe.has_permission('Item Price','read'):
        frappe.throw('Ordering User requires native Item Price Read',frappe.PermissionError)
    rows=frappe.get_all('Item Price',filters={'price_list':policy.price_list,'item_code':item},
        fields=['name','uom','supplier','customer','valid_from','valid_upto','price_list_rate'],
        order_by='valid_from desc, name asc',limit_page_length=0)
    valid=[]
    for row in rows:
        if (row.uom not in (None,'',frappe.db.get_value('Item',item,'stock_uom'))
                or row.supplier not in (None,'',policy.internal_supplier)
                or row.customer not in (None,'',policy.internal_customer)
                or row.valid_from and getdate(row.valid_from)>getdate(today())
                or row.valid_upto and getdate(row.valid_upto)<getdate(today())):
            continue
        if number(row.price_list_rate)>0:
            valid.append(row)
    if not valid:
        frappe.throw('No valid approved internal Item Price for '+item+' / '+policy.price_list)
    rank=lambda r:(bool(r.supplier)+bool(r.customer),str(r.valid_from or ''))
    best=max(rank(r) for r in valid); winners=[r for r in valid if rank(r)==best]
    if len({number(r.price_list_rate) for r in winners})!=1:
        frappe.throw('Ambiguous approved internal Item Prices for '+item)
    require_native(frappe.get_doc('Item Price',winners[0].name))
    return float(number(winners[0].price_list_rate))


def _taxes(doc,kind,name):
    source=frappe.get_doc(kind,name);require_native(source)
    doc.taxes_and_charges=name
    doc.set('taxes',[])
    allowed=('charge_type','row_id','account_head','description','included_in_print_rate',
        'included_in_paid_amount','cost_center','rate','tax_amount','category','add_deduct_tax')
    for row in source.taxes:
        account=frappe.get_doc('Account',row.account_head); require_native(account)
        if account.company!=doc.company:
            frappe.throw('Tax account belongs to a different Company')
        doc.append('taxes',{k:row.get(k) for k in allowed if doc.meta.get_field('taxes')
            and frappe.get_meta(doc.meta.get_field('taxes').options).has_field(k)})


def _check(doc,request,policy,selling=False):
    company=policy.manufacturing_company if selling else policy.source_company
    party=policy.internal_customer if selling else policy.internal_supplier
    warehouse=policy.manufacturing_warehouse if selling else policy.receiving_warehouse
    if (doc.company!=company or doc.get('customer' if selling else 'supplier')!=party
            or doc.currency!=policy.currency or doc.get('selling_price_list' if selling else 'buying_price_list')!=policy.price_list
            or doc.taxes_and_charges!=(policy.selling_taxes if selling else policy.buying_taxes)
            or doc.cfg_b2b_request!=request.name or doc.docstatus==2):
        frappe.throw('Target order header changed; reconcile the existing order')
    expected={r.source_line:r for r in request.items}
    if len(doc.items)!=len(expected) or len({r.cfg_b2b_source_line for r in doc.items})!=len(expected):
        frappe.throw('Target order line identities changed; reconcile')
    for row in doc.items:
        source=expected.get(row.cfg_b2b_source_line)
        if (not source or row.item_code!=source.item_code or row.stock_uom!=source.stock_uom
                or row.uom!=source.stock_uom or abs(number(row.qty)-number(source.qty))>number('0.000001')
                or number(row.conversion_factor)!=1 or row.warehouse!=warehouse
                or number(row.rate)!=number(price(policy,source.item_code,source.qty))):
            frappe.throw('Target Item/UOM/quantity/warehouse/internal price differs; reconcile')
    require_native(doc,'read')


def purchase_order(command,payload):
    request,policy=actor(command,payload);_capabilities()
    name=frappe.db.get_value('Purchase Order',{'cfg_b2b_request':request.name},'name')
    if name:
        doc=frappe.get_doc('Purchase Order',name)
    else:
        doc=frappe.new_doc('Purchase Order')
        doc.update(dict(company=policy.source_company,supplier=policy.internal_supplier,
            transaction_date=today(),schedule_date=max(str(r.delivery_date) for r in request.items),
            currency=policy.currency,buying_price_list=policy.price_list,
            set_warehouse=policy.receiving_warehouse,cfg_b2b_request=request.name))
        for row in request.items:
            rate=price(policy,row.item_code,row.qty)
            doc.append('items',dict(item_code=row.item_code,qty=row.qty,uom=row.stock_uom,
                stock_uom=row.stock_uom,conversion_factor=1,schedule_date=row.delivery_date,
                warehouse=policy.receiving_warehouse,rate=rate,price_list_rate=rate,
                cfg_b2b_source_line=row.source_line))
        doc.set_missing_values();_taxes(doc,'Purchase Taxes and Charges Template',policy.buying_taxes)
        doc.calculate_taxes_and_totals()
        require_native(doc,'create');doc.insert(ignore_permissions=False)
    _check(doc,request,policy)
    if doc.docstatus==0:
        require_native(doc,'write');require_native(doc,'submit');doc.submit()
    return doc


def sales_order(command,payload):
    request,policy=actor(command,payload);_capabilities()
    po=frappe.get_doc('Purchase Order',request.purchase_order);require_native(po)
    if po.docstatus!=1:
        frappe.throw('Exact internal Purchase Order must be submitted before creating manufacturer SO')
    name=frappe.db.get_value('Sales Order',{'cfg_b2b_request':request.name,'cfg_b2b_origin':'Manufacturer Target','company':policy.manufacturing_company},'name')
    if name:
        doc=frappe.get_doc('Sales Order',name)
    else:
        from erpnext.buying.doctype.purchase_order.purchase_order import make_inter_company_sales_order
        doc=make_inter_company_sales_order(po.name)
        # The native mapper can choose an ambiguous party. Do not overwrite it.
        if doc.company!=policy.manufacturing_company or doc.customer!=policy.internal_customer:
            frappe.throw('Native intercompany mapper selected another Company/Customer; correct internal party setup')
        doc.update(dict(cfg_b2b_origin='Manufacturer Target',cfg_b2b_request=request.name,
            cfg_fulfilment_mode='Order to Make',cfg_b2b_policy=policy.name,
            cfg_manufacturing_company=policy.manufacturing_company,set_warehouse=policy.manufacturing_warehouse,
            delivery_date=max(str(r.delivery_date) for r in request.items)))
        by_po={r.name:r for r in po.items};by_source={r.source_line:r for r in request.items}
        for row in doc.items:
            source=by_po.get(row.get('purchase_order_item'))
            if not source:
                frappe.throw('Native mapper lost exact Purchase Order Item lineage')
            line=by_source[source.cfg_b2b_source_line]
            row.cfg_b2b_source_line=line.source_line;row.cfg_fulfilment_mode='Order to Make'
            row.warehouse=policy.manufacturing_warehouse;row.delivery_date=line.delivery_date
        doc.set_missing_values();_taxes(doc,'Sales Taxes and Charges Template',policy.selling_taxes)
        doc.calculate_taxes_and_totals()
        _check(doc,request,policy,True)
        # Both inspected native v15 versions mis-handle reciprocal header updates.
        # Validate the real PO relationship explicitly before native submit, then
        # apply only those system-maintained references after both orders exist.
        from erpnext.accounts.doctype.sales_invoice.sales_invoice import validate_inter_company_party
        validate_inter_company_party('Sales Order',doc.customer,doc.company,po.name)
        doc.inter_company_order_reference=None
        require_native(doc,'create');doc.insert(ignore_permissions=False)
    _check(doc,request,policy,True)
    if doc.docstatus==0:
        require_native(doc,'write');require_native(doc,'submit');doc.submit()
    if doc.inter_company_order_reference not in (None,'',po.name) or po.inter_company_order_reference not in (None,'',doc.name):
        frappe.throw('Native counterpart reference already belongs to another order; reconcile')
    require_native(doc,'write');require_native(po,'write')
    # Controlled nonfinancial reference feedback, never native quantity/status edits.
    doc.db_set('inter_company_order_reference',po.name)
    po.db_set('inter_company_order_reference',doc.name)
    for row in doc.items:
        if row.purchase_order!=po.name or row.purchase_order_item not in {r.name for r in po.items}:
            frappe.throw('Native Sales Order lost its exact internal PO row relationship')
    return doc
