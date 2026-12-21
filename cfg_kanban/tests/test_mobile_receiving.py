"""Fixed receiving adapters with native-shaped rows. No ERP/S3/stock writes.

ERPNext's actual ledger/QA/controller acceptance remains in TEST_MOBILE_RECEIVING.
"""
import contextlib
import json
import math
import sys
import types
import threading
import unittest
from unittest.mock import patch
from pathlib import Path

from cfg_kanban.tests.test_mobile_phase1 import Env, Doc, Row, load
from cfg_kanban.services import permission_bridge_model as model

ROOT = Path(__file__).resolve().parents[1]


class NativeDoc(Doc):
    def __getattribute__(self, key):
        if key == 'items' and 'items' in self: return self['items']
        return super().__getattribute__(key)


class ReceivingTests(unittest.TestCase):
    def setUp(self):
        self.e = Env(); self.addCleanup(self.e.close)
        self.e.f.DoesNotExistError = KeyError
        self.profile = self.e.rows['CFG Kanban Operator Profile']['PROFILE']
        self.profile.responsibilities += [Row(responsibility='Receive'), Row(responsibility='Supplier Receiving')]
        self.profile.erp_bridge_roles = [Row(erp_role='Receiving Role', company='A', responsibility=r) for r in ('Receive','Supplier Receiving')]
        self.matrix = Row(company='A', panel='Receive Stock', view_enabled=1, operate_enabled=1,
            receive_transfers=1, receive_supplier=1, post_receipts=1)
        self.profile.mobile_access.append(self.matrix)
        self.e.pair(); self.actor = self.e.identity.authenticate()
        self.e.settings.allow_receiving = 1
        self.e.add('User','executor',enabled=1,user_type='System User')
        self.e.add('Role','Receiving Role',disabled=0)
        self.setup = self.e.add('CFG Kanban Permission Bridge','BRIDGE',company='A',enabled=1,allow_mobile_receiving=1,execution_user='executor')
        self.denied = set(); self.fields = {}; self.calls = []; self.native_calls = []; self.sequence = 0
        self.e.f.has_permission = lambda dt,right,**kw:(dt,right) not in self.denied
        self.e.f.get_meta = self.meta
        bridge_scope = load('services/permission_bridge.py',dict(frappe=self.e.f,model=model,contextmanager=contextlib.contextmanager))
        self.bridge = types.ModuleType('cfg_kanban.services.permission_bridge'); self.bridge.__dict__.update(bridge_scope)
        self.operations = types.ModuleType('cfg_kanban.services.mobile_operations'); self.operations.__dict__.update(self.e.op)
        self.logistics = types.ModuleType('cfg_kanban.api.logistics')
        self.logistics._require_route_responsibility = self.responsibility
        self.logistics._can_view_all = lambda p:False
        self.logistics._responsibilities = lambda p:{r.responsibility for r in p.responsibilities}
        self.logistics.get_manifest = lambda name,token:dict(can_receive=self.manifest.state!='Received', confidential_rate=999)
        self.logistics.scan_receipt_tag = self.scan
        self.logistics.confirm_receipt = self.confirm_transfer
        self.logistics.receive_supplier_purchase = self.confirm_supplier
        self.logistics._resolve_kanban_card_scan = lambda scan:None
        purchase = types.ModuleType('cfg_kanban.services.purchase_replenishment'); purchase.receipt_context = self.purchase_context
        access = types.ModuleType('cfg_kanban.services.task_access'); access.can_view_all_service_tasks = lambda p:False
        events = types.ModuleType('cfg_kanban.services.events'); events.record = lambda *a,**kw:self.calls.append(('audit',kw))
        modules = {m.__name__:m for m in (self.bridge,self.operations,self.logistics,purchase,access,events)}
        self.extra = patch.dict(sys.modules,modules); self.extra.start(); self.addCleanup(self.extra.stop)
        import cfg_kanban.services as services
        # A pre-imported package attribute is different from the import registry.
        self.attributes = patch.multiple(services,permission_bridge=self.bridge,mobile_operations=self.operations,create=True)
        self.attributes.start(); self.addCleanup(self.attributes.stop)
        scope=load('services/mobile_receiving.py',dict(frappe=self.e.f,identity=self.e.identity,bridge=self.bridge,model=model,
            contextmanager=contextlib.contextmanager,cint=self.e.util.cint,flt=lambda x:float(x or 0),getdate=self.e.util.getdate,
            math=math,grant=__import__('cfg_kanban.services.mobile_access',fromlist=['grant']).grant,
            can_operate=__import__('cfg_kanban.services.mobile_access',fromlist=['can_operate']).can_operate))
        self.service = types.ModuleType('cfg_kanban.services.mobile_receiving'); self.service.__dict__.update(scope)
        self.more = patch.dict(sys.modules,{self.service.__name__:self.service}); self.more.start(); self.addCleanup(self.more.stop)
        self.route=self.add('CFG Kanban Logistics Route','ROUTE',active=1,source_company='A',destination_company='A',
            source_warehouse='MAIN',destination_warehouse='DEST',route_type='Internal Warehouse Transfer',receipt_responsibility='Receive',modified='route-1')
        for name in ('MAIN','DEST','TRANSIT','REJECTED'): self.add('Warehouse',name,company='A',disabled=0,is_group=0)
        self.manifest=self.add('CFG Kanban Movement Manifest','M',source_company='A',destination_company='A',source_warehouse='MAIN',destination_warehouse='DEST',transit_warehouse='TRANSIT',
            state='Awaiting Receipt',manifest_type='Internal Warehouse Transfer',internal_transfer_mode='Goods in Transit',logistics_route='ROUTE',modified='manifest-1',auto_submit_internal_receipt=1,
            dispatch_stock_entry='OUT',lines=[Row(doctype='CFG Kanban Manifest Line',name='TAG-ROW',handling_unit='HU-1',item_code='SKU-A',batch_no='BATCH-A',stock_uom='Nos',dispatch_qty=2,receipt_scanned=0,line_kind='Tagged Stock'),
                Row(doctype='CFG Kanban Manifest Line',name='LOOSE-ROW',handling_unit=None,item_code='SKU-B',stock_uom='Nos',dispatch_qty=3,receipt_scanned=0,line_kind='ERP Stock without Physical Tag')])
        self.add('CFG Kanban Handling Unit','HU-1',current_warehouse='TRANSIT')
        self.master=self.add('CFG Kanban Master','MASTER',company='A',control_type='Purchase Replenishment',destination_warehouse='DEST',rejected_warehouse='REJECTED',modified='master-1',
            receipt_posting_mode='Submit After Receiver Confirmation',allow_partial_receipt=1,over_receipt_tolerance_pct=0)
        self.po=self.add('Purchase Order','PO-1',company='A',docstatus=1,status='To Receive and Bill',supplier='SUPPLIER',modified='po-1',
            items=[Row(doctype='Purchase Order Item',name='POI-1',item_code='SKU-A',qty=10,received_qty=0,stock_qty=120,uom='Box',stock_uom='Nos',conversion_factor=12)])
        self.cycle=self.add('CFG Kanban Cycle','CYCLE',company='A',kanban_master='MASTER',destination_warehouse='DEST',purchase_order='PO-1',purchase_order_item='POI-1',
            item_code='SKU-A',status='Ordered',purchase_status='Ordered',modified='cycle-1',blocked=0)
        self.http_request=self.e.f.local.request
        self.e.f.local.request=None
    def add(self,dt,name,**kw):
        original=self.e.add(dt,name,**kw);doc=NativeDoc(original);object.__setattr__(doc,'_env',self.e);self.e.rows[dt][name]=doc;return doc
    def meta(self,dt):
        rows=[Row(role='Receiving Role',read=1,write=1,create=1,submit=1)]
        return Row(name=dt,permissions=rows,is_submittable=1,get_field=lambda key:self.fields.get((dt,key),Row(fieldname=key,permlevel=0)))
    def responsibility(self,p,r,stage):
        if r not in {x.responsibility for x in p.responsibilities}:raise PermissionError('Responsibility revoked')
    def args(self,kind='transfer',**kw):return dict(company='A',**({'manifest_name':'M'}if kind=='transfer'else{'cycle_name':'CYCLE'}),**kw)
    def purchase_context(self,name):
        row=self.po.items[0]
        return dict(cycle=name,purchase_order=self.po.name,supplier=self.po.supplier,item_code=row.item_code,purchase_uom=row.uom,stock_uom=row.stock_uom,conversion_factor=row.conversion_factor,
            ordered_qty=row.qty,received_qty=row.received_qty,outstanding_qty=row.qty-row.received_qty,outstanding_stock_qty=(row.qty-row.received_qty)*12,warehouse='DEST',rejected_warehouse='REJECTED',receipt_posting_mode=self.master.receipt_posting_mode,allow_partial_receipt=True)
    def scan(self,name,scan,nonce,token):
        if scan!='HU-1':raise ValueError('This Handling Unit is not listed on the selected Manifest')
        self.manifest.lines[0].receipt_scanned=1
        self.manifest.modified='scanned'
    def confirm_transfer(self,name,nonce,token):
        if not self.manifest.lines[0].receipt_scanned:raise ValueError('Scan every Manifest tag')
        internal=self.manifest.manifest_type=='Internal Warehouse Transfer'
        d=self.add('Stock Entry'if internal else'Purchase Receipt','IN',company='A',purpose='Material Transfer',docstatus=int(self.manifest.auto_submit_internal_receipt),cfg_movement_manifest='M',cfg_transfer_stage='Receipt',outgoing_stock_entry='OUT',
            items=[Row(cfg_manifest_line=r.name,cfg_handling_unit=r.handling_unit,item_code=r.item_code,batch_no=r.batch_no,qty=r.dispatch_qty,uom=r.stock_uom,t_warehouse='DEST',s_warehouse='TRANSIT',warehouse='DEST')for r in self.manifest.lines])
        self.service.protect_document(self.actor,d,'before_submit'if d.docstatus else'validate')
        self.manifest['receipt_stock_entry'if internal else'receipt_purchase_receipt']=d.name;self.manifest.state='Received'if d.docstatus else'Receipt Document Pending';self.manifest.modified='posted'
        self.native_calls.append(('transfer',nonce))
    def confirm_supplier(self,name,**kw):
        qty=kw['delivered_qty'];accepted=kw['accepted_qty'];rejected=kw['rejected_qty']
        if qty<=0 or min(accepted,rejected)<0 or abs(qty-accepted-rejected)>0.000001:raise ValueError('Delivered Qty must equal Accepted Qty plus Rejected Qty')
        if qty>self.po.items[0].qty-self.po.items[0].received_qty:raise ValueError('Outstanding quantity exceeded')
        self.sequence+=1
        d=self.add('Purchase Receipt','PR-'+str(self.sequence),company='A',docstatus=int(self.master.receipt_posting_mode=='Submit After Receiver Confirmation'),cfg_kanban_cycle=name,
            items=[Row(item_code='SKU-A',purchase_order='PO-1',purchase_order_item='POI-1',uom='Box',stock_uom='Nos',conversion_factor=12,
                qty=accepted,received_qty=qty,rejected_qty=rejected,warehouse='DEST',rejected_warehouse='REJECTED')])
        self.service.protect_document(self.actor,d,'before_submit'if d.docstatus else'validate')
        self.cycle.latest_purchase_receipt=d.name;self.cycle.modified='receipt-'+d.name
        if d.docstatus:self.po.items[0].received_qty+=qty;self.po.modified='received-'+d.name
        self.native_calls.append(('supplier',kw['event_token']))
        return dict(purchase_receipt=d.name,docstatus=d.docstatus)
    def post_transfer(self,**kw):
        self.service.invoke(self.actor,'receive_transfer_scan',self.args(scan_value='HU-1'),'scan-key')
        basis=self.service.transfer_context(self.actor,self.args())['basis']
        return self.service.invoke(self.actor,'receive_transfer_confirm',self.args(basis=basis,loose_counts={'LOOSE-ROW':3},**kw),'post-key')
    def post_supplier(self,**kw):
        basis=self.service.supplier_context(self.actor,self.args('supplier'))['basis']
        return self.service.invoke(self.actor,'receive_supplier_confirm',self.args('supplier',basis=basis,delivered_qty=2,accepted_qty=1.5,rejected_qty=.5,**kw),'supplier-key')

    def test_shared_supplier_scope_uses_its_own_company_opt_in_and_existing_role_checks(self):
        self.setup.allow_supplier_receiving = 1
        self.setup.allow_mobile_receiving = 0
        self.matrix.receive_supplier = 0
        selected = self.service._supplier(self.actor, self.args('supplier'), lock=True,
                                         bridge_flag='allow_supplier_receiving')
        self.assertEqual(selected[2].name, 'PO-1')
        self.assertEqual(selected[3].name, 'POI-1')
        self.assertEqual(selected[4].execution_user, 'executor')
        self.denied.add(('Purchase Order', 'read'))
        with self.assertRaises(PermissionError):
            self.service._supplier(self.actor, self.args('supplier'), bridge_flag='allow_supplier_receiving')
        self.denied.clear()
        self.profile.erp_bridge_roles = []
        with self.assertRaises(PermissionError):
            self.service._supplier(self.actor, self.args('supplier'), bridge_flag='allow_supplier_receiving')

    def test_matrix_is_off_by_default_and_cannot_grant_erp_or_company_scope(self):
        for change in ('setting','matrix','posting','company','responsibility','bridge','native','mirrored'):
            with self.subTest(change=change):
                with contextlib.ExitStack() as stack:
                    if change=='setting':stack.enter_context(patch.dict(self.e.settings,allow_receiving=0))
                    if change=='matrix':stack.enter_context(patch.dict(self.matrix,receive_transfers=0))
                    if change=='posting':stack.enter_context(patch.dict(self.matrix,post_receipts=0))
                    if change=='company':stack.enter_context(patch.dict(self.manifest,destination_company='B'))
                    if change=='responsibility':stack.enter_context(patch.dict(self.profile,responsibilities=[]))
                    if change=='bridge':stack.enter_context(patch.dict(self.setup,allow_mobile_receiving=0))
                    if change=='native':self.denied.add(('Warehouse','read'))
                    if change=='mirrored':stack.enter_context(patch.dict(self.profile,erp_bridge_roles=[]))
                    with self.assertRaises(PermissionError):self.service.authorize(self.actor,'receive_transfer_confirm',self.args())
                self.denied.clear()
        self.assertEqual(self.native_calls,[])
    def test_panel_is_separate_and_supplier_access_can_be_revoked_independently(self):
        self.assertIn('Receive Stock',self.e.op['panels'](self.actor,'A'))
        self.matrix.receive_supplier=0
        self.service.authorize(self.actor,'receive_transfer',self.args())
        with self.assertRaises(PermissionError):self.service.authorize(self.actor,'receive_supplier',self.args('supplier'))
        self.matrix.receive_transfers=0
        self.assertNotIn('Receive Stock',self.e.op['panels'](self.actor,'A'))
    def test_receiving_matrix_requires_admin_supported_type_and_explicit_posting_prerequisites(self):
        ns=load('services/mobile_access.py',dict(frappe=self.e.f,cint=self.e.util.cint))
        self.profile.get_doc_before_save=lambda:None
        ns['validate_profile'](self.profile)
        for values in (dict(panel='Logistics'),dict(operate_enabled=0),dict(receive_supplier=0,receive_transfers=0)):
            with patch.dict(self.matrix,values),self.assertRaises(ValueError):ns['validate_profile'](self.profile)
        self.e.f.session.user='ordinary-user'
        with self.assertRaises(PermissionError):ns['validate_profile'](self.profile)
        for name,field in (('cfg_kanban_mobile_settings','allow_receiving'),('cfg_kanban_permission_bridge','allow_mobile_receiving')):
            data=json.loads((ROOT/'cfg_kanban/doctype'/name/(name+'.json')).read_text())
            self.assertEqual(next(r for r in data['fields'] if r['fieldname']==field)['default'],'0')

    def test_permission_fields_and_native_read_restrictions_are_retained(self):
        self.fields[('CFG Kanban Movement Manifest','destination_warehouse')]=Row(permlevel=1)
        with self.assertRaises(PermissionError):self.service.authorize(self.actor,'receive_transfer',self.args())
        self.fields.clear();self.e.f.permissions.get_user_permissions=lambda user:{'Company':['B']}
        self.e.f.permissions.get_allowed_docs_for_doctype=lambda entries,dt:entries
        with self.assertRaisesRegex(PermissionError,'Company restrictions'):self.service.authorize(self.actor,'receive_transfer',self.args())
    def test_outbound_direct_recovery_and_changed_routes_stay_outside_receiving(self):
        for values in (dict(state='Draft'),dict(internal_transfer_mode='Direct Transfer'),dict(dispatch_recovery_review='KDR'),dict(source_warehouse='WRONG')):
            with patch.dict(self.manifest,values),self.assertRaises(PermissionError):self.service.authorize(self.actor,'receive_transfer',self.args())
    def test_two_kinds_of_pending_work_and_exact_po_choices_do_not_expose_prices(self):
        data=self.service.list_work(self.actor,{'company':'A'})
        self.assertEqual({r['kind']for r in data['rows']},{'transfer','supplier'})
        text=json.dumps(data);self.assertNotIn('rate',text);self.assertNotIn('amount',text)
        choices=self.service.lookup(self.actor,dict(company='A',scan_value='PO-1'))
        self.assertEqual(choices['kind'],'choices');self.assertEqual(choices['rows'][0]['name'],'CYCLE')
        with self.assertRaisesRegex(ValueError,'Ordinary POs'):self.service.lookup(self.actor,dict(company='A',scan_value='UNLINKED-PO'))
    def test_readback_drops_receipts_after_grant_revocation(self):
        args={'company':'A'};value=self.service.list_work(self.actor,args)
        self.profile.responsibilities=[Row(responsibility='Supplier Receiving')]
        current=self.e.op['_current_result'](self.actor,'receive_list',value,args)
        self.assertEqual([r['kind']for r in current['rows']],['supplier'])
    def test_transfer_reuses_native_scans_full_receipt_and_submitted_feedback(self):
        data=self.post_transfer();self.assertEqual(data['document']['docstatus'],1);self.assertEqual(data['state'],'Received')
        self.assertEqual(self.native_calls,[('transfer','post-key')]);self.assertNotIn('receiving_scope',self.actor)
        self.assertIn(('CFG Kanban Movement Manifest','M'),self.e.locks)
        again=self.service.invoke(self.actor,'receive_transfer_confirm',self.args(basis=data['basis'],loose_counts={}), 'retry-key')
        self.assertEqual(again['document']['name'],'IN');self.assertEqual(len(self.native_calls),1)
        self.assertEqual(len([c for c in self.calls if c[0]=='audit']),1)
    def test_transfer_requires_tags_exact_untagged_counts_and_fresh_basis(self):
        basis=self.service.transfer_context(self.actor,self.args())['basis']
        with self.assertRaisesRegex(ValueError,'Scan every'):self.service.invoke(self.actor,'receive_transfer_confirm',self.args(basis=basis,loose_counts={'LOOSE-ROW':3}),'key')
        for counts in ({},{'LOOSE-ROW':2},{'LOOSE-ROW':'NaN'},{'LOOSE-ROW':3,'OTHER':1}):
            with self.subTest(counts=counts),self.assertRaises(ValueError):self.service.invoke(self.actor,'receive_transfer_confirm',self.args(basis=basis,loose_counts=counts),'key')
        self.service.invoke(self.actor,'receive_transfer_scan',self.args(scan_value='HU-1'),'scan')
        with self.assertRaisesRegex(ValueError,'changed'):self.service.invoke(self.actor,'receive_transfer_confirm',self.args(basis=basis,loose_counts={'LOOSE-ROW':3}),'key')
        with self.assertRaisesRegex(ValueError,'not listed'):self.service.invoke(self.actor,'receive_transfer_scan',self.args(scan_value='WRONG'),'scan')
        self.assertEqual(self.native_calls,[])
    def test_intercompany_receipt_uses_destination_company_without_broadening_pairing(self):
        self.manifest.update(source_company='B',manifest_type='Intercompany Handover',auto_submit_receipt_pr=1,lines=self.manifest.lines[:1])
        self.route.update(source_company='B',route_type='Intercompany Handover')
        self.service.invoke(self.actor,'receive_transfer_scan',self.args(scan_value='HU-1'),'scan')
        basis=self.service.transfer_context(self.actor,self.args())['basis']
        result=self.service.invoke(self.actor,'receive_transfer_confirm',self.args(basis=basis,loose_counts={}),'post')
        self.assertEqual(result['document']['doctype'],'Purchase Receipt')
        self.assertEqual(result['document']['docstatus'],1)
        self.assertEqual(self.e.identity._companies(self.actor['device']),['A'])
        self.assertEqual(self.service._authority(self.actor,'A','Receive')[1]['context']['company'],'A')

    def test_draft_transfer_is_not_presented_as_stock_received(self):
        self.manifest.auto_submit_internal_receipt=0
        result=self.post_transfer();self.assertEqual(result['document']['docstatus'],0);self.assertEqual(result['state'],'Receipt Document Pending')
    def test_supplier_partial_accepted_rejected_uom_and_receipt_attribution(self):
        result=self.post_supplier();self.assertEqual(result['document']['name'],'PR-1');self.assertEqual(result['document']['docstatus'],1)
        self.assertEqual(self.po.items[0].received_qty,2);self.assertEqual(result['outstanding_stock_qty'],96)
        self.assertEqual(self.native_calls,[('supplier','supplier-key')]);self.assertIn(('Purchase Order','PO-1'),self.e.locks)
    def test_supplier_basis_invalidates_two_phones_seeing_same_outstanding_quantity(self):
        old=self.service.supplier_context(self.actor,self.args('supplier'))['basis'];self.post_supplier()
        with self.assertRaisesRegex(ValueError,'changed'):self.service.invoke(self.actor,'receive_supplier_confirm',self.args('supplier',basis=old,delivered_qty=2,accepted_qty=2),'second-phone')
        self.assertEqual(len(self.native_calls),1)
    def test_locking_basis_does_not_reuse_an_older_repeatable_read_snapshot(self):
        old_basis=self.service.supplier_context(self.actor,self.args('supplier'))['basis']
        stale_po=NativeDoc(dict(self.po));stale_po['items']=[Row(dict(row)) for row in self.po.items]
        stale_cycle=NativeDoc(dict(self.cycle))
        self.po.items[0].received_qty=3;self.po.modified='committed-elsewhere'
        original=self.e.f.get_doc
        def snapshot(doctype,name=None,**kw):
            if not kw.get('for_update'):
                if doctype=='Purchase Order' and name=='PO-1':return stale_po
                if doctype=='CFG Kanban Cycle' and name=='CYCLE':return stale_cycle
            return original(doctype,name,**kw)
        self.e.f.get_doc=snapshot
        with self.assertRaisesRegex(ValueError,'changed'):
            self.service.invoke(self.actor,'receive_supplier_confirm',self.args('supplier',basis=old_basis,delivered_qty=8,accepted_qty=8,rejected_qty=0),'waiting-device')
        self.assertEqual(self.native_calls,[])

    def test_supplier_quantity_policy_is_checked_against_locked_po_before_native_posting(self):
        basis=self.service.supplier_context(self.actor,self.args('supplier'))['basis']
        for values in (dict(delivered_qty=11,accepted_qty=11,rejected_qty=0),dict(delivered_qty=2,accepted_qty=1,rejected_qty=0),dict(delivered_qty=0,accepted_qty=0,rejected_qty=0)):
            with self.subTest(values=values),self.assertRaises(ValueError):
                self.service.invoke(self.actor,'receive_supplier_confirm',self.args('supplier',basis=basis,**values),'invalid-qty')
        self.master.allow_partial_receipt=0
        with self.assertRaisesRegex(ValueError,'partial'):self.post_supplier()
        self.master.allow_partial_receipt=1;self.master.rejected_warehouse=None
        with self.assertRaisesRegex(ValueError,'Rejected Warehouse'):self.post_supplier()
        self.assertEqual(self.native_calls,[])

    def test_supplier_draft_never_allows_a_second_receipt(self):
        self.master.receipt_posting_mode='Require Supervisor Approval';result=self.post_supplier()
        self.assertEqual(result['document']['docstatus'],0);self.assertFalse(result['can_receive'])
        with self.assertRaisesRegex(ValueError,'existing draft'):self.post_supplier()
        self.assertEqual(len(self.native_calls),1)
    def test_supplier_foreign_closed_mismatched_and_nonfinite_inputs_are_rejected(self):
        for doc,values in ((self.po,dict(company='B')),(self.po,dict(status='Closed')),(self.po,dict(docstatus=0)),(self.cycle,dict(purchase_order_item='WRONG'))):
            with patch.dict(doc,values),self.assertRaises(PermissionError):self.service.supplier_context(self.actor,self.args('supplier'))
        basis=self.service.supplier_context(self.actor,self.args('supplier'))['basis']
        with self.assertRaisesRegex(ValueError,'finite'):self.service.invoke(self.actor,'receive_supplier_confirm',self.args('supplier',basis=basis,delivered_qty='nan',accepted_qty=1),'key')
    def test_mirrored_submit_and_executor_submit_are_both_required(self):
        self.denied.add(('Purchase Receipt','submit'))
        with self.assertRaises(PermissionError):self.post_supplier()
        self.assertEqual(self.native_calls,[])
        self.denied.clear()
        before=self.meta
        def no_submit(dt):
            m=before(dt)
            if dt=='Purchase Receipt':m.permissions[0].submit=0
            return m
        self.e.f.get_meta=no_submit
        with self.assertRaises(PermissionError):self.post_supplier()
    def test_fixed_receiving_dispatch_rejects_identity_targets_and_restores_private_user(self):
        for extra in (dict(warehouse='WRONG'),dict(user='Administrator'),dict(method='frappe.client.insert')):
            with self.assertRaises(PermissionError):self.service.authorize(self.actor,'receive_supplier_confirm',dict(self.args('supplier'),**extra))
        value=self.e.op['_invoke'](self.actor,'receive_supplier',self.args('supplier'),'read')
        self.assertEqual(value['purchase_order'],'PO-1');self.assertEqual(self.e.f.session.user,'Administrator')
    def test_parent_document_fence_cannot_authorise_any_other_receipt(self):
        self.post_supplier();receipt=self.e.rows['Purchase Receipt']['PR-1']
        # Run the exact parent again with altered Company, purpose, PO or warehouse.
        scope=dict(kind='supplier',company='A',cycle='CYCLE',purchase_order='PO-1',purchase_order_item='POI-1',item_code='SKU-A',uom='Box',stock_uom='Nos',conversion_factor=12,
            destination='DEST',rejected_warehouse='REJECTED',target='Purchase Receipt',delivered_qty=2,accepted_qty=1.5,rejected_qty=.5,setup=self.setup,permission=self.service._authority(self.actor,'A','Supplier Receiving')[1])
        self.actor['receiving_scope']=scope
        for fields in (dict(company='B'),dict(cfg_kanban_cycle='OTHER'),dict(is_return=1)):
            with patch.dict(receipt,fields),self.assertRaises(PermissionError):self.service.protect_document(self.actor,receipt,'before_submit')
        for fields in (dict(warehouse='MAIN'),dict(purchase_order_item='OTHER'),dict(conversion_factor=1),dict(qty=3)):
            with patch.dict(receipt.items[0],fields),self.assertRaises(PermissionError):self.service.protect_document(self.actor,receipt,'before_submit')
        del self.actor['receiving_scope']
        with self.assertRaises(PermissionError):self.service.protect_document(self.actor,receipt)
    def test_duplicate_mobile_confirmation_queues_one_original_request_and_rejects_payload_changes(self):
        self.e.f.local.request=self.http_request
        password=types.ModuleType('frappe.utils.password');password.encrypt=lambda v:v;password.decrypt=lambda v:v
        args=self.args('supplier',basis=self.service.supplier_context(self.actor,self.args('supplier'))['basis'],delivered_qty=2,accepted_qty=2,rejected_qty=0)
        with patch.dict(sys.modules,{password.__name__:password}):
            first=self.e.op['submit']('receive_supplier_confirm',args,'same-receipt-request-1234')
            again=self.e.op['submit']('receive_supplier_confirm',args,'same-receipt-request-1234')
            self.assertEqual(first['job'],again['job']);self.assertEqual(len(self.e.queue),1)
            with self.assertRaisesRegex(PermissionError,'different details'):
                self.e.op['submit']('receive_supplier_confirm',dict(args,accepted_qty=1),'same-receipt-request-1234')
            self.matrix.post_receipts=0;self.e.f.local.request=None
            self.e.op['execute'](first['job'])
            self.assertEqual(self.e.rows[self.e.identity.JOB][first['job']].state,'Denied')
        self.assertEqual(self.native_calls,[])

    def test_two_devices_racing_use_parent_row_locks_before_checking_receipt_basis(self):
        # Model transaction-held SQL row locks; no claim of MariaDB acceptance.
        basis=self.service.supplier_context(self.actor,self.args('supplier'))['basis']
        locks={};guard=threading.Lock();local=threading.local();original=self.e.f.get_doc
        def locked_doc(doctype,name=None,**kw):
            if kw.get('for_update'):
                with guard:lock=locks.setdefault((doctype,name),threading.RLock())
                lock.acquire();local.held.append(lock)
            return original(doctype,name,**kw)
        self.e.f.get_doc=locked_doc
        barrier=threading.Barrier(2);outcomes=[]
        def run():
            local.held=[];barrier.wait()
            try:
                self.service.invoke(self.actor,'receive_supplier_confirm',self.args('supplier',basis=basis,delivered_qty=2,accepted_qty=2,rejected_qty=0),'racing-device')
                outcomes.append('recorded')
            except ValueError as error:outcomes.append(str(error))
            finally:
                for lock in reversed(local.held):lock.release()
        threads=[threading.Thread(target=run)for _ in range(2)]
        for thread in threads:thread.start()
        for thread in threads:thread.join(timeout=5);self.assertFalse(thread.is_alive())
        self.assertEqual(outcomes.count('recorded'),1);self.assertEqual(len(self.native_calls),1)
        self.assertTrue(any('changed' in value for value in outcomes))

    def test_office_recovery_reads_native_receipt_and_pending_command_without_reposting(self):
        from cfg_kanban.services.idempotency import canonical_key
        password=types.ModuleType('frappe.utils.password');password.decrypt=lambda v:v
        ns=load('services/mobile_review.py',dict(frappe=self.e.f,identity=self.e.identity,json=json,
            cint=self.e.util.cint,now_datetime=lambda:self.e.tick,fingerprint=model.fingerprint))
        job=Row(operation='receive_supplier_confirm',employee='AHMAD',company='A',requested_on=self.e.tick,
            request_key='original-device-key',encrypted_request=json.dumps(self.args('supplier')))
        command=self.add('CFG ERP Command','CMD',status='Pending',command_type='Create Purchase Receipt',
            target_doctype='Purchase Receipt',idempotency_key=canonical_key('purchase-receipt','CYCLE',job.request_key))
        with patch.dict(sys.modules,{password.__name__:password}):
            self.assertTrue(ns['facts'](job)['pending_posting'])
            self.add('Purchase Receipt','PR-RECOVERY',company='A',docstatus=0)
            command.status='Completed';command.target_document='PR-RECOVERY'
            facts=ns['facts'](job)
            self.assertTrue(facts['native_receiving_receipt']);self.assertFalse(facts['pending_posting'])
        self.assertEqual(self.native_calls,[])

    def test_without_fixed_scope_all_other_mobile_receiving_fences_stay_closed(self):
        marker=self.e.identity.ACTOR.set(self.actor)
        try:
            with self.assertRaises(PermissionError):self.e.op['protect_receiving'](Row(doctype='Purchase Receipt'))
            with self.assertRaises(PermissionError):self.e.op['protect_receiving'](Row(doctype='Stock Entry',purpose='Material Receipt'))
        finally:self.e.identity.ACTOR.reset(marker)


if __name__=='__main__':unittest.main()
