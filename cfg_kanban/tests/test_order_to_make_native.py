"""Opt-in native v15 acceptance against explicitly configured DEV fixtures only.

No fixture or site config is created here. FrappeTestCase rolls back new records;
real after-commit/worker and concurrency acceptance also needs the manual matrix.
"""
import unittest
try:
    import frappe
    from frappe.tests.utils import FrappeTestCase
    NATIVE=True
except ImportError:
    FrappeTestCase=unittest.TestCase
    NATIVE=False


@unittest.skipUnless(NATIVE,'Requires an installed development Bench')
class TestOrderToMakeNative(FrappeTestCase):
    def setUp(self):
        super().setUp()
        keys=('cfg_b2b_test_policy','cfg_b2b_test_customer','cfg_b2b_test_seller_user','cfg_b2b_test_selling_price_list')
        if not frappe.conf.get('cfg_b2b_allow_test_transactions') or any(not frappe.conf.get(k) for k in keys):
            self.skipTest('Configure explicit dev fixtures and cfg_b2b_allow_test_transactions; never enable on production')
        from cfg_kanban.services.order_to_make import configuration
        self.policy=configuration(frappe.get_doc('CFG Kanban Intercompany Order Policy',frappe.conf.cfg_b2b_test_policy))
        self.original=frappe.session.user
        self.addCleanup(frappe.set_user,self.original)

    def test_native_order_chain_and_retry_have_no_forced_batch_or_wo(self):
        from frappe.utils import add_days,today
        from cfg_kanban.services import order_to_make as service
        mapping=self.policy.items[0]
        frappe.set_user(frappe.conf.cfg_b2b_test_seller_user)
        source=frappe.new_doc('Sales Order')
        source.update(dict(company=self.policy.source_company,customer=frappe.conf.cfg_b2b_test_customer,
            transaction_date=today(),delivery_date=add_days(today(),7),currency=self.policy.currency,
            selling_price_list=frappe.conf.cfg_b2b_test_selling_price_list,
            cfg_fulfilment_mode='Order to Make',cfg_b2b_policy=self.policy.name))
        source.append('items',dict(item_code=mapping.item_code,qty=100,uom=mapping.stock_uom,
            delivery_date=source.delivery_date,warehouse=self.policy.receiving_warehouse,cfg_fulfilment_mode='Order to Make'))
        source.set_missing_values();source.insert(ignore_permissions=False);source.submit()
        request_name=frappe.db.get_value('CFG Kanban B2B Order',{'source_sales_order':source.name},'name')
        self.assertTrue(request_name)
        service.execute(request_name)
        request=frappe.get_doc('CFG Kanban B2B Order',request_name)
        self.assertEqual(request.status,'Demand Waiting Approval',request.last_error)
        purchase=frappe.get_doc('Purchase Order',request.purchase_order)
        target=frappe.get_doc('Sales Order',request.sales_order)
        self.assertEqual((purchase.docstatus,target.docstatus),(1,1))
        self.assertEqual((purchase.company,target.company),(self.policy.source_company,self.policy.manufacturing_company))
        self.assertEqual((purchase.supplier,target.customer),(self.policy.internal_supplier,self.policy.internal_customer))
        self.assertEqual((purchase.inter_company_order_reference,target.inter_company_order_reference),(target.name,purchase.name))
        self.assertEqual(target.items[0].purchase_order_item,purchase.items[0].name)
        demand=frappe.get_doc('CFG Kanban Demand',request.items[0].sales_demand)
        self.assertEqual((demand.production_policy,demand.recommended_qty,demand.maximum_authorized_qty),('Sales Order Exact Quantity',100,100))
        self.assertFalse(frappe.db.get_value('Item',mapping.item_code,'has_batch_no'))
        self.assertFalse(frappe.db.exists('Work Order',{'cfg_sales_order':target.name}))
        service.execute(request_name)
        self.assertEqual(frappe.db.count('Purchase Order',{'cfg_b2b_request':request.name}),1)
        self.assertEqual(frappe.db.count('Sales Order',{'cfg_b2b_request':request.name,'cfg_b2b_origin':'Manufacturer Target'}),1)
        self.assertEqual(frappe.db.count('CFG Kanban Demand',{'source_claim':request.items[0].claim_key}),1)

    def test_native_execution_user_has_no_stock_or_production_create_authority(self):
        for doctype in ('Stock Entry','Work Order','Sales Invoice','Purchase Invoice','Delivery Note','Purchase Receipt'):
            self.assertFalse(frappe.has_permission(doctype,'create',user=self.policy.execution_user),doctype)
