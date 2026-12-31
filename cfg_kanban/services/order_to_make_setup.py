"""Additive B2B metadata only. Never enable a route, assign users or replay SOs."""
import frappe


def fields():
    def f(name,label,kind='Data',**kwargs):
        return dict(fieldname=name,label=label,fieldtype=kind,module='CFG Kanban',**kwargs)
    modes='\nStock\nOrder to Make'
    return {
        'Customer':[
            f('cfg_default_fulfilment_mode','Default Fulfilment Mode','Select',options='Stock\nOrder to Make',default='Stock',insert_after='customer_group'),
            f('cfg_b2b_policy','Default Intercompany Order Policy','Link',options='CFG Kanban Intercompany Order Policy',insert_after='cfg_default_fulfilment_mode')],
        'Sales Order':[
            f('cfg_fulfilment_mode','Fulfilment Mode','Select',options=modes,insert_after='customer'),
            f('cfg_b2b_policy','Intercompany Order Policy',read_only=1,insert_after='cfg_fulfilment_mode'),
            f('cfg_manufacturing_company','Manufacturing Company',read_only=1,insert_after='cfg_b2b_policy'),
            f('cfg_b2b_origin','B2B Origin',read_only=1,hidden=1,no_copy=1),
            f('cfg_b2b_status','Back-to-Back Status',read_only=1,no_copy=1,insert_after='cfg_manufacturing_company'),
            f('cfg_b2b_request','Back-to-Back Request',read_only=1,no_copy=1,insert_after='cfg_b2b_status')],
        'Sales Order Item':[
            f('cfg_fulfilment_mode','Fulfilment Mode','Select',options=modes,insert_after='item_code'),
            f('cfg_b2b_source_line','Original Seller SO Item',read_only=1,no_copy=1)],
        'Purchase Order':[f('cfg_b2b_request','Back-to-Back Request',read_only=1,no_copy=1,unique=1,insert_after='supplier')],
        'Purchase Order Item':[f('cfg_b2b_source_line','Original Seller SO Item',read_only=1,no_copy=1)],
        'Work Order':[f('cfg_sales_order_item_row','Exact Sales Order Item',read_only=1,insert_after='cfg_sales_order')],
        'CFG Kanban Handling Unit':[f('exact_sales_claim','Exact Sales Source Claim',read_only=1,insert_after='work_order')],
    }


def indexes():
    for doctype,columns,name in [
        ('CFG Kanban B2B Order',['status','next_attempt_on'],'cfg_b2b_due'),
        ('CFG Kanban B2B Order',['source_sales_order'],'cfg_b2b_source'),
        ('CFG Kanban B2B Order Line',['parent','source_line'],'cfg_b2b_line'),
        ('CFG Kanban Handling Unit',['exact_sales_claim'],'cfg_exact_tag_claim')]:
        if frappe.db.exists('DocType',doctype):
            frappe.db.add_index(doctype,columns,name)


def validate_existing():
    for doctype, additions in fields().items():
        if not frappe.db.exists('DocType',doctype):
            continue
        meta=frappe.get_meta(doctype)
        for field in additions:
            saved=meta.get_field(field['fieldname'])
            if saved and (saved.fieldtype!=field['fieldtype'] or
                    (field.get('options') is not None and saved.options!=field['options'])):
                frappe.throw('B2B field collision on '+doctype+'.'+field['fieldname']+'; review site customization before migration')
