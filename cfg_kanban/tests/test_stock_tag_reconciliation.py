"""Real reconciliation and quantity-ledger control flow; synthetic ERP/SQL boundary only."""
import copy
import datetime as dt
import json
import math
import types
import unittest
from contextvars import ContextVar
from unittest.mock import Mock, patch
from cfg_kanban.tests import test_container_repacking as base

HU=base.HU
DT='CFG Kanban Stock Tag Reconciliation'
Row=base.Row


class TestStockTagReconciliation(unittest.TestCase):
    def setUp(self):
        self.h=base.RepackHarness();self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.data=self.h.data;self.f=self.h.frappe
        self.data[DT]={};self.denied=set();self.references={};self.queries=[];self.dimension='cfg_process_certificate_set'
        self.erp={('TEST','STORE','PRODUCT','BATCH'):{'CERTSET':10}}
        self.closing={}
        self.bundled={};self.whole=False;self.fail_audit=False;self.row_sequence=0
        self.data[HU]['S'].original_qty=10
        self.data['Company']={'TEST':Row(doctype='Company',name='TEST'),'OTHER':Row(doctype='Company',name='OTHER')}
        self.data['Warehouse']={name:Row(doctype='Warehouse',name=name,company='TEST',disabled=0,is_group=0) for name in ('STORE','DEST')}
        self.data['Warehouse']['FOREIGN']=Row(doctype='Warehouse',name='FOREIGN',company='OTHER',disabled=0,is_group=0)
        self.data['Item']={'PRODUCT':Row(doctype='Item',name='PRODUCT',is_stock_item=1,stock_uom='Kg',has_serial_no=0)}
        self.data['Batch']={'BATCH':Row(doctype='Batch',name='BATCH',item='PRODUCT')}
        self.data['Stock Entry']={};self.data['Serial and Batch Bundle']={}
        self.profile=Row(employee='EMP',kanban_role='Supervisor',allowed_operations=[],allowed_workstations=[],responsibilities=[Row(responsibility='Logistics Reconciliation')],view_all_responsibilities=0)
        self.session=Row(name='SESSION',terminal_user='terminal')
        self.auth=Mock(return_value=(self.profile,self.session));self.certificates=types.SimpleNamespace(
            _certificate_sources=Mock(return_value=[Row(certificate_type='Expiry',certified_qty=10)]),
            _available_certificate_qty=Mock(side_effect=lambda p:p.certified_qty))
        self.old_sql=self.f.db.sql;self.f.db.sql=self.sql
        self.f.db.get_value=self.value;self.f.db.exists=self.exists;self.f.db.table_exists=lambda d:True
        self.f.get_doc=self.doc;self.f.get_list=self.get_list
        self.f.get_meta=lambda dt:Row(has_field=lambda field:field in ('batch_no','is_cancelled','serial_and_batch_bundle',self.dimension))
        self.f.PermissionError=PermissionError;self.f.session=Row(user='terminal')
        def throw(message,exc=ValueError):raise exc(message)
        self.f.throw=throw
        self.service=base.functions('services/stock_tag_reconciliation.py',None,dict(frappe=self.f,math=math,json=json,
            hashlib=__import__('hashlib'),ContextVar=ContextVar,datetime=dt.datetime,cint=lambda v:int(v or 0),flt=lambda v:float(v or 0),
            now_datetime=lambda:dt.datetime(2026,12,1,12),canonical_key=lambda *v:__import__('hashlib').sha256(json.dumps(v,default=str).encode()).hexdigest(),
            get_datetime=lambda value:value if isinstance(value,dt.datetime) else dt.datetime.fromisoformat(value),
            require_operator=self.auth,resolve_logistics_scan=self.h.resolve,post_quantity_event=self.h.service.post_quantity_event,
            certificates=self.certificates,record=self.record))
        # The real current Manifest/Delivery guard reads through the same SQL fixture.
        self.patch=patch.dict(__import__('sys').modules,{'cfg_kanban.services.container_repacking':self.h.service})
        self.patch.start();self.addCleanup(self.patch.stop)
        self.data[DT]['REC1']=Row(doctype=DT,name='REC1',state='Draft',company='TEST',warehouse='STORE',item_code='PRODUCT',
            reason='Verified external ERP use',lines=[],scan_value=None)
        self.load()
    def doc(self,doctype,name=None,**kw):
        values=copy.deepcopy(doctype if isinstance(doctype,dict) else self.data[doctype][name]);outer=self
        class Doc(Row):
            def check_permission(doc,permission):
                if (doc.doctype,doc.name,permission) in outer.denied:raise PermissionError('Native permission denied')
            def as_dict(doc):return copy.deepcopy(Row(doc))
            def set(doc,key,value):doc[key]=value
            def append(doc,key,value):
                row=Row(copy.deepcopy(value));outer.row_sequence+=1
                row.name=row.get('name') or 'ROW'+str(outer.row_sequence)
                doc[key].append(row);return row
            def get_doc_before_save(doc):return copy.deepcopy(outer.data.get(doc.doctype,{}).get(doc.name))
            def save(doc,**kwargs):
                if doc.doctype==DT:outer.service.validate_document(doc)
                outer.data[doc.doctype][doc.name]=Row(copy.deepcopy(dict(doc)));return doc
            def insert(doc,**kwargs):
                doc.name=doc.get('name') or str(len(outer.data.setdefault(doc.doctype,{}))+1)
                outer.data[doc.doctype][doc.name]=Row(copy.deepcopy(dict(doc)));return doc
        return Doc(values)
    def matches(self,row,filters):
        for key,value in (filters or {}).items():
            if isinstance(value,list):
                op,test=value;actual=row.get(key)
                if op=='in' and actual not in test:return False
                if op=='!=' and actual==test:return False
                if op=='>' and not actual>test:return False
            elif row.get(key)!=value:return False
        return True
    def get_list(self,doctype,filters=None,pluck=None,**kwargs):
        rows=[r for r in self.data.get(doctype,{}).values() if self.matches(r,filters)]
        rows=sorted(rows,key=lambda r:r.name)[:kwargs.get('limit_page_length',500)]
        return [r[pluck] for r in rows] if pluck else copy.deepcopy(rows)
    def exists(self,doctype,filters):
        if (doctype,str(filters)) in self.references:return True
        return any(self.matches(r,filters) for r in self.data.get(doctype,{}).values())
    def value(self,doctype,filters,field,**kwargs):
        if doctype=='Inventory Dimension':return Row(source_fieldname='process_certificate_set',target_fieldname=self.dimension,disabled=0) if self.dimension else None
        if doctype=='UOM':return self.whole
        row=self.data.get(doctype,{}).get(filters) if isinstance(filters,str) else next((r for r in self.data.get(doctype,{}).values() if self.matches(r,filters)),None)
        if isinstance(field,list):return Row({k:row.get(k) for k in field}) if row else None
        return row.get(field) if row else None
    def sql(self,query,args=None,as_dict=False):
        self.queries.append((query,args));args=args or ()
        if 'from `tabBin`' in query:return [('BIN',)]
        if 'join `tabCFG Kanban Dispatch Plan` plan' in query:return [('ACTIVE',)] if 'CFG Kanban Dispatch Allocation' in self.references else []
        if 'from `tabStock Ledger Entry`' in query:
            if query.lstrip().startswith('select sle.name'):
                return []  # No legacy batch/bundle history in this operational fixture.
            if query.lstrip().startswith('select sle.qty_after_transaction'):
                key=(*args[:3],'')
                balance=self.closing.get(key,sum(self.erp.get(key,{}).values()))
                return [Row(qty_after_transaction=balance)]
            data=self.bundled if 'join `tabSerial and Batch Entry`' in query else self.erp
            result=data.get(tuple(args[:4]),{})
            return [Row(certificate=(k if self.dimension else ''),qty=v) for k,v in result.items()]
        if 'from `tabCFG Kanban Handling Unit`' in query and 'inventory_company=' in query:
            company,warehouse,item,batch=args
            return [Row(copy.deepcopy(r)) for r in self.data[HU].values() if r.get('inventory_company')==company and r.get('current_warehouse')==warehouse and r.get('item_code')==item and (r.get('batch_no') or '')==batch and r.identity_state=='Active' and r.tag_kind!='Reusable Container']
        if 'from `tabCFG Kanban Dispatch Allocation` allocation' in query:
            return [('BLOCKED',)] if 'CFG Kanban Dispatch Allocation' in self.references else []
        if 'parent.state=\'Applied\'' in query:
            if 'limit 1' in query:
                return [(p.name,) for p in self.data[DT].values() if p.state=='Applied' for r in p.lines if r.selected and r.transfer_stock_entry==args][:1]
            entry,detail,batch=args
            return [Row(name=r.name,verified_qty=r.verified_qty) for p in self.data[DT].values() if p.state=='Applied' for r in p.lines if r.selected and r.transfer_stock_entry==entry and r.transfer_detail==detail and (r.batch_no or '')==batch]
        for doctype in ('CFG Kanban Container Content','CFG Kanban Dispatch Allocation','CFG Kanban Delivery Allocation','CFG Kanban Operation Material Draw','CFG Kanban Stock Adoption'):
            if query.startswith('select name from `tab'+doctype+'`'):
                return [('BLOCKED',)] if doctype in self.references else []
        return self.old_sql(query,args,as_dict=as_dict)
    def record(self,*a,**kw):
        if self.fail_audit:raise ValueError('Audit unavailable')
        return self.h.record(*a,**kw)
    def call(self,method,*args,**kwargs):
        before=copy.deepcopy(self.data)
        try:return self.service[method](*args,**kwargs)
        except BaseException:
            self.data.clear();self.data.update(before);raise
    def load(self,**kw):return self.call('load_tags','REC1','TOKEN',**kw)
    def choose(self,qty,tag='S',destination='STORE',entry=None,detail=None):
        row=next(r for r in self.data[DT]['REC1'].lines if r.handling_unit==tag)
        row.update(selected=1,verified_qty=qty,destination_warehouse=destination,transfer_stock_entry=entry,transfer_detail=detail)
        return row
    def review(self):return self.call('review','REC1','TOKEN')
    def apply(self,key=None):return self.call('apply','REC1',key or self.data[DT]['REC1'].review_hash,'TOKEN')
    def stock_snapshot(self):return {d:copy.deepcopy(self.data.get(d,{})) for d in ('Stock Entry','Delivery Note','Purchase Receipt','Stock Ledger Entry','Bin')}
    def browser_document(self):
        values=json.loads(json.dumps(self.doc(DT,'REC1').as_dict(),default=str))
        values['lines']=[Row(row) for row in values['lines']]
        return self.doc(values)
    def transfer(self,qty=10,tag_qty=None):
        self.data['Stock Entry']['SE1']=Row(doctype='Stock Entry',name='SE1',docstatus=1,purpose='Material Transfer',company='TEST',modified='2026-12-01 10:00:00',items=[Row(name='SED1',idx=1,item_code='PRODUCT',stock_uom='Kg',s_warehouse='STORE',t_warehouse='DEST',process_certificate_set='CERTSET',transfer_qty=qty,batch_no='BATCH')])
        self.erp[('TEST','STORE','PRODUCT','BATCH')]={'CERTSET':0};self.erp[('TEST','DEST','PRODUCT','BATCH')]={'CERTSET':qty}
        self.choose(qty if tag_qty is None else tag_qty,destination='DEST',entry='SE1',detail='SED1')
    def unresolved_fixture(self):
        self.excess_fixture()
        self.data[HU]['S'].process_certificate_set='CERTSET'
        self.erp={('TEST','STORE','PRODUCT',''):{'CERTSET':2000}}
        self.closing={('TEST','STORE','PRODUCT',''):2121}
    def test_unresolved_certificate_allocation_loads_tags_without_guessing_bucket_stock(self):
        self.unresolved_fixture();stock=self.stock_snapshot();self.load()
        doc=self.data[DT]['REC1'];rows=json.loads(doc.balance_json)
        total=next(row for row in rows if row.get('is_scope_total'))
        buckets=[row for row in rows if not row.get('is_scope_total')]
        self.assertEqual(doc.state,'Draft');self.assertEqual(len(doc.lines),2)
        self.assertEqual((total['erp_qty'],total['tagged_qty'],total['tagged_excess']),(2121,2474,353))
        self.assertIn('certificate movement totals differ',total['allocation_warning'])
        self.assertEqual(total['certificate_movement_quantities'],{'CERTSET':2000})
        self.assertEqual({row['certificate_set'] for row in buckets},{'','CERTSET'})
        for row in buckets:
            self.assertTrue(row['allocation_unresolved']);self.assertIsNone(row['erp_qty'])
            self.assertIsNone(row['tagged_excess']);self.assertIsNone(row['untagged_qty'])
        self.assertEqual(self.stock_snapshot(),stock);self.assertFalse(self.data[base.LEDGER])
    def test_zero_tag_can_apply_while_allocation_and_53_total_excess_remain_visible(self):
        self.unresolved_fixture();self.load();self.choose(0)
        other=copy.deepcopy(self.data[HU]['T']);stock=self.stock_snapshot()
        result=json.loads(self.review().review_json)
        total=next(row for row in result['balances'] if row.get('is_scope_total'))
        self.assertTrue(result['has_unresolved_allocations']);self.assertTrue(result['has_remaining_excess'])
        self.assertEqual((total['tagged_before'],total['tagged_after'],total['erp_qty'],total['tag_excess_after']),(2474,2174,2121,53))
        self.apply();self.assertTrue(self.apply()['already_applied'])
        self.assertEqual((self.data[HU]['S'].current_qty,self.data[HU]['S'].identity_state),(0,'Empty'))
        self.assertEqual(self.data[HU]['S'].process_certificate_set,'CERTSET')
        self.assertEqual(self.data[HU]['T'],other);self.assertEqual(self.stock_snapshot(),stock)
        self.assertEqual(len(self.data[base.LEDGER]),1)
        self.assertTrue(json.loads(self.data[DT]['REC1'].review_json)['has_unresolved_allocations'])
    def test_all_tags_zero_does_not_claim_the_certificate_allocation_is_resolved(self):
        self.unresolved_fixture();self.load();self.choose(0);self.choose(0,tag='T')
        result=json.loads(self.review().review_json)
        self.assertTrue(result['has_unresolved_allocations']);self.assertFalse(result['has_remaining_excess'])
        total=next(row for row in result['balances'] if row.get('is_scope_total'))
        self.assertEqual((total['tagged_after'],total['untagged_after']),(0,2121))
        self.apply();self.assertEqual(self.data[HU]['T'].current_qty,0)
    def test_unknown_allocation_cannot_fund_an_increase_even_with_total_erp_headroom(self):
        self.unresolved_fixture();self.closing[('TEST','STORE','PRODUCT','')]=3000
        self.data[HU]['S'].update(current_qty=250,available_qty=250)
        self.certificates._certificate_sources.return_value=[Row(certificate_type='Expiry',certified_qty=300)]
        self.load();self.choose(260)
        with self.assertRaisesRegex(ValueError,'only verified same-warehouse quantity decreases'):self.review()
        self.assertFalse(self.data[base.LEDGER])
    def test_unknown_allocation_cannot_fund_a_relocation_with_valid_transfer_evidence(self):
        self.unresolved_fixture();self.load();self.transfer(qty=300)
        self.data['Stock Entry']['SE1']['items'][0].update(batch_no=None,stock_uom='Nos')
        self.erp[('TEST','DEST','PRODUCT','')]={'CERTSET':300}
        self.closing[('TEST','DEST','PRODUCT','')]=300
        with self.assertRaisesRegex(ValueError,'only verified same-warehouse quantity decreases'):self.review()
        self.assertFalse(self.data[base.LEDGER]);self.assertEqual(self.data[HU]['S'].current_warehouse,'STORE')
    def test_unknown_allocation_noop_and_genuine_negative_total_remain_blocked(self):
        self.unresolved_fixture();self.load();self.choose(300)
        with self.assertRaisesRegex(ValueError,'only verified same-warehouse quantity decreases'):self.review()
        self.closing[('TEST','STORE','PRODUCT','')]=-1;self.choose(0)
        with self.assertRaisesRegex(ValueError,'negative ERP closing'):self.review()
        self.assertFalse(self.data[base.LEDGER])
    def test_changed_unresolved_certificate_history_invalidates_the_saved_review(self):
        self.unresolved_fixture();self.load();self.choose(0);self.review()
        self.erp[('TEST','STORE','PRODUCT','')]={'CERTSET':2001}
        with self.assertRaisesRegex(ValueError,'changed'):self.apply()
        self.assertEqual(self.data[HU]['S'].current_qty,300);self.assertFalse(self.data[base.LEDGER])
    def test_repaired_certificate_history_requires_new_review_and_removes_warning(self):
        self.unresolved_fixture();self.load();self.choose(0);self.review()
        self.erp[('TEST','STORE','PRODUCT','')]={'CERTSET':2000,'':121}
        with self.assertRaisesRegex(ValueError,'changed'):self.apply()
        result=json.loads(self.review().review_json)
        self.assertFalse(result['has_unresolved_allocations'])
        self.assertFalse(any(row.get('is_scope_total') for row in result['balances']))
        self.apply();self.assertEqual(self.data[HU]['S'].current_qty,0)
    def test_unresolved_allocation_preserves_link_scan_counts_and_native_permissions(self):
        self.unresolved_fixture();self.load();self.choose(0)
        self.data[DT]['REC1'].lines=[row for row in self.data[DT]['REC1'].lines if row.handling_unit=='S']
        self.load(tag_name='T');self.load(scan_value='T')
        self.assertEqual(len(self.data[DT]['REC1'].lines),2)
        self.assertEqual(next(row for row in self.data[DT]['REC1'].lines if row.handling_unit=='S').verified_qty,0)
        self.denied.add(('Warehouse','STORE','read'))
        with self.assertRaises(PermissionError):self.load()
        self.assertFalse(self.data[base.LEDGER])
    def test_invalid_closing_quantity_is_not_downgraded_to_allocation_warning(self):
        self.unresolved_fixture();self.closing[('TEST','STORE','PRODUCT','')]=None
        with self.assertRaisesRegex(ValueError,'closing quantity is missing'):self.load()
        self.assertFalse(self.data[base.LEDGER])

    def excess_fixture(self):
        self.data[HU]['S'].update(current_qty=300,available_qty=300,original_qty=300,
            stock_uom='Nos',batch_no=None,process_certificate_set=None)
        self.h.stock('T',2174,original_qty=2174)
        self.data[HU]['T'].update(stock_uom='Nos',batch_no=None,process_certificate_set=None)
        self.data['Item']['PRODUCT'].stock_uom='Nos'
        self.erp={('TEST','STORE','PRODUCT',''):{'':2121}}
        self.load();self.choose(0)
    def new_reconciliation(self,name,tag,quantity):
        self.data[DT][name]=Row(doctype=DT,name=name,state='Draft',company='TEST',warehouse='STORE',
            item_code='PRODUCT',reason='Verified remaining tag count',lines=[],scan_value=None)
        self.call('load_tags',name,'TOKEN',tag_name=tag)
        row=next(r for r in self.data[DT][name].lines if r.handling_unit==tag)
        row.update(selected=1,verified_qty=quantity)
        return row
    def test_zero_one_300_piece_tag_leaves_53_excess_on_other_tags_and_retries_once(self):
        self.excess_fixture();untouched=copy.deepcopy(self.data[HU]['T']);erp=self.stock_snapshot()
        result=json.loads(self.review().review_json)
        self.assertTrue(result['reductions_only']);self.assertTrue(result['has_remaining_excess'])
        balance=result['balances'][0]
        self.assertEqual((balance['tagged_before'],balance['tagged_after'],balance['erp_qty'],
                          balance['tag_excess_before'],balance['tag_excess_after']),(2474,2174,2121,353,53))
        self.assertEqual(balance['untagged_after'],0)
        self.apply();self.assertTrue(self.apply()['already_applied'])
        self.assertEqual((self.data[HU]['S'].current_qty,self.data[HU]['S'].identity_state),(0,'Empty'))
        self.assertEqual(self.data[HU]['T'],untouched);self.assertEqual(self.stock_snapshot(),erp)
        self.assertEqual(len(self.data[base.LEDGER]),1)
        self.assertEqual(self.data[DT]['REC1'].state,'Applied')
        self.assertEqual(json.loads(self.data[DT]['REC1'].review_json)['balances'][0]['tag_excess_after'],53)
    def test_later_separate_tag_correction_can_clear_the_remaining_excess(self):
        self.excess_fixture();self.review();self.apply()
        self.new_reconciliation('REC2','T',2121)
        reviewed=self.call('review','REC2','TOKEN')
        result=json.loads(reviewed.review_json)
        self.assertFalse(result['has_remaining_excess'])
        self.assertEqual((result['balances'][0]['tagged_before'],result['balances'][0]['tagged_after']),(2174,2121))
        self.call('apply','REC2',reviewed.review_hash,'TOKEN')
        self.assertEqual(self.data[HU]['T'].current_qty,2121)
        self.assertEqual(self.data[HU]['S'].current_qty,0)
        self.assertEqual(len(self.data[base.LEDGER]),2)
    def test_positive_decrease_and_zero_erp_can_be_corrected_one_tag_at_a_time(self):
        self.h.stock('T',10,original_qty=10);self.erp[('TEST','STORE','PRODUCT','BATCH')]={'CERTSET':0}
        self.load();self.choose(8)
        balance=json.loads(self.review().review_json)['balances'][0]
        self.assertEqual((balance['tagged_before'],balance['tagged_after'],balance['tag_excess_after']),(20,18,18))
        self.apply();self.assertEqual(self.data[HU]['S'].current_qty,8)
        self.assertEqual(self.data[HU]['T'].current_qty,10)
    def test_increase_cannot_be_masked_by_a_larger_selected_decrease(self):
        self.h.stock('T',10,original_qty=20)
        self.certificates._certificate_sources.return_value=[Row(certificate_type='Expiry',certified_qty=20)]
        self.erp[('TEST','STORE','PRODUCT','BATCH')]={'CERTSET':5}
        self.load();self.choose(0);self.choose(11,tag='T')
        with self.assertRaisesRegex(ValueError,'exceeds ERP'):self.review()
        self.assertFalse(self.data[base.LEDGER])
    def test_mixed_decrease_and_increase_can_apply_when_every_scope_fits_erp(self):
        self.h.stock('T',5,original_qty=10);self.load();self.choose(0);self.choose(8,tag='T')
        result=json.loads(self.review().review_json)
        self.assertFalse(result['reductions_only']);self.assertFalse(result['has_remaining_excess'])
        self.apply()
        self.assertEqual((self.data[HU]['S'].current_qty,self.data[HU]['T'].current_qty),(0,8))
    def test_relocation_still_requires_complete_source_and_destination_erp_coverage(self):
        self.h.stock('T',10,original_qty=10);self.load();self.transfer(qty=6)
        with self.assertRaisesRegex(ValueError,'exceeds ERP'):self.review()
        self.assertFalse(self.data[base.LEDGER]);self.assertEqual(self.data[HU]['S'].current_warehouse,'STORE')
    def test_negative_erp_still_blocks_zero_count_correction(self):
        self.erp[('TEST','STORE','PRODUCT','BATCH')]={'CERTSET':-1};self.choose(0)
        with self.assertRaisesRegex(ValueError,'exceeds ERP'):self.review()
        self.assertFalse(self.data[base.LEDGER])
    def test_erp_change_requires_new_review_even_for_partial_decrease(self):
        self.excess_fixture();self.review();self.erp[('TEST','STORE','PRODUCT','')]={'':2120}
        with self.assertRaisesRegex(ValueError,'changed'):self.apply()
        self.assertEqual(self.data[HU]['S'].current_qty,300);self.assertFalse(self.data[base.LEDGER])
    def test_unselected_tag_change_requires_new_review_before_partial_apply(self):
        self.excess_fixture();self.review()
        self.data[HU]['T'].update(current_qty=2173,available_qty=2173)
        with self.assertRaisesRegex(ValueError,'changed'):self.apply()
        self.assertEqual(self.data[HU]['S'].current_qty,300);self.assertFalse(self.data[base.LEDGER])
    def test_two_reviewed_partial_corrections_must_refresh_after_first_apply(self):
        self.excess_fixture();self.review();self.new_reconciliation('REC2','T',2150)
        reviewed=self.call('review','REC2','TOKEN');self.apply()
        with self.assertRaisesRegex(ValueError,'changed'):
            self.call('apply','REC2',reviewed.review_hash,'TOKEN')
        self.assertEqual(self.data[HU]['T'].current_qty,2174)
        reviewed=self.call('review','REC2','TOKEN')
        self.call('apply','REC2',reviewed.review_hash,'TOKEN')
        self.assertEqual(self.data[HU]['T'].current_qty,2150)
        self.assertEqual(json.loads(self.data[DT]['REC2'].review_json)['balances'][0]['tag_excess_after'],29)
    def test_excluded_tag_remains_in_partial_excess_audit_and_is_not_changed(self):
        self.excess_fixture();doc=self.doc(DT,'REC1')
        doc.lines=[row for row in doc.lines if row.handling_unit=='S'];doc.save()
        balance=json.loads(self.review().review_json)['balances'][0]
        self.assertEqual((balance['tagged_after'],balance['tag_excess_after']),(2174,53))
        self.apply();self.assertEqual(self.data[HU]['T'].current_qty,2174)

    def test_decrease_one_of_two_tags_preserves_other_tag_metadata_and_erp(self):
        self.h.stock('T',10,original_qty=10);self.erp[('TEST','STORE','PRODUCT','BATCH')]={'CERTSET':15};self.load();self.choose(5)
        stock=self.stock_snapshot();unchanged=copy.deepcopy(self.data[HU]['T']);meta={k:self.data[HU]['S'].get(k) for k in ('expiry_date','process_certificate_set','batch_no','quality_state')}
        panel=self.review();self.assertEqual(panel.state,'Reviewed');self.assertFalse(self.data[base.LEDGER])
        result=self.apply();self.assertFalse(result['already_applied']);self.assertEqual(self.data[HU]['S'].current_qty,5)
        self.assertEqual(self.data[HU]['T'],unchanged);self.assertEqual(self.stock_snapshot(),stock)
        self.assertEqual({k:self.data[HU]['S'].get(k) for k in meta},meta)
        self.assertEqual(len(self.data[base.LEDGER]),1)
    def test_full_external_consumption_sets_empty_without_reusing_label(self):
        self.erp[('TEST','STORE','PRODUCT','BATCH')]={'CERTSET':0};self.choose(0);self.review();self.apply()
        self.assertEqual(self.data[HU]['S'].identity_state,'Empty');self.assertEqual(self.data[HU]['S'].current_qty,0)
        self.assertEqual(self.data[HU]['S'].handling_unit_id,'S')
    def test_remaining_erp_stock_stays_untagged(self):
        self.choose(6);r=json.loads(self.review().review_json)['balances'][0]
        self.assertEqual((r['erp_qty'],r['tagged_after'],r['untagged_after']),(10,6,4))
    def test_relocates_existing_tag_using_posted_transfer_only_once(self):
        self.transfer();before=self.stock_snapshot();self.review();self.apply();self.assertEqual(self.data[HU]['S'].current_warehouse,'DEST')
        count=len(self.data[base.LEDGER]);self.assertTrue(self.apply()['already_applied']);self.assertEqual(len(self.data[base.LEDGER]),count)
        self.assertEqual(self.stock_snapshot(),before);self.assertEqual(len(self.data[base.EVENT]),1)
    def test_combined_external_consumption_and_transfer(self):
        self.transfer(qty=6);self.review();self.apply()
        self.assertEqual((self.data[HU]['S'].current_qty,self.data[HU]['S'].current_warehouse),(6,'DEST'))
        self.assertEqual(len(self.data[base.LEDGER]),2)
    def test_erp_balance_change_after_review_rejects_without_partial_updates(self):
        self.choose(8);self.review();self.erp[('TEST','STORE','PRODUCT','BATCH')]={'CERTSET':9};before=copy.deepcopy(self.data)
        with self.assertRaisesRegex(ValueError,'changed'):self.apply()
        self.assertEqual(self.data,before)
    def test_changed_tag_after_review_is_blocked(self):
        self.choose(8);self.review();self.data[HU]['S'].current_qty=9;self.data[HU]['S'].available_qty=9
        with self.assertRaisesRegex(ValueError,'tag changed'):self.apply()
        self.assertFalse(self.data[base.LEDGER])
    def test_partial_decrease_keeps_certificate_excess_separate_from_other_erp_stock(self):
        self.choose(8);self.erp[('TEST','STORE','PRODUCT','BATCH')]={'OTHER-CERT':10}
        result=json.loads(self.review().review_json)
        balances={row['certificate_set']:row for row in result['balances']}
        self.assertTrue(result['has_remaining_excess'])
        self.assertEqual((balances['CERTSET']['erp_qty'],balances['CERTSET']['tag_excess_after']),(0,8))
        self.assertEqual((balances['OTHER-CERT']['erp_qty'],balances['OTHER-CERT']['untagged_after']),(10,10))
        self.apply();self.assertEqual(self.data[HU]['S'].process_certificate_set,'CERTSET')
    def test_missing_transfer_wrong_row_wrong_warehouse_and_unsubmitted_evidence_block(self):
        for field,value in [('docstatus',0),('company','OTHER'),('purpose','Material Issue')]:
            self.transfer();self.data['Stock Entry']['SE1'][field]=value
            with self.assertRaises(ValueError):self.review()
        self.transfer();self.data[DT]['REC1'].lines[0].transfer_detail='BAD'
        with self.assertRaisesRegex(ValueError,'exact Stock Entry Detail'):self.review()
        self.transfer();self.data['Stock Entry']['SE1']['items'][0].s_warehouse='OTHER'
        with self.assertRaisesRegex(ValueError,'does not match'):self.review()
    def test_capacity_is_shared_between_tags_in_one_request(self):
        self.h.stock('T',6,original_qty=6);self.load();self.transfer(qty=10,tag_qty=6)
        self.choose(6,tag='T',destination='DEST',entry='SE1',detail='SED1')
        with self.assertRaisesRegex(ValueError,'insufficient'):self.review()
    def test_previously_applied_transfer_claim_cannot_be_reused(self):
        self.transfer(qty=6);self.review();self.apply()
        self.h.stock('T',6,original_qty=6)
        self.data[DT]['REC1']=Row(doctype=DT,name='REC1',state='Draft',company='TEST',warehouse='STORE',item_code='PRODUCT',reason='Other count',lines=[])
        # Keep the first immutable audit under its own record name.
        prior=Row(doctype=DT,name='PRIOR',state='Applied',lines=[Row(name='OLD',selected=1,verified_qty=6,transfer_stock_entry='SE1',transfer_detail='SED1',batch_no='BATCH')]);self.data[DT]['PRIOR']=prior
        self.load();self.choose(6,tag='T',destination='DEST',entry='SE1',detail='SED1')
        with self.assertRaisesRegex(ValueError,'already used'):self.review()
    def test_native_company_and_tag_permissions_and_supervisor_authority(self):
        self.choose(8);self.denied.add((HU,'S','write'))
        with self.assertRaises(PermissionError):self.review()
        self.denied.clear();self.profile.kanban_role='Operator'
        with self.assertRaises(PermissionError):self.review()
        self.profile.kanban_role='Supervisor';self.profile.allowed_operations=['Packing']
        with self.assertRaises(PermissionError):self.review()
    def test_every_active_commitment_blocks_correction(self):
        self.choose(8)
        for doctype in ('CFG Kanban Container Content','CFG Kanban Dispatch Allocation','CFG Kanban Delivery Allocation','CFG Kanban Operation Material Draw','CFG Kanban Stock Adoption'):
            self.references={doctype:True}
            with self.subTest(doctype=doctype),self.assertRaises(ValueError):self.review()
        self.assertFalse(self.data[base.LEDGER])
    def test_reserved_and_serial_or_virtual_tags_are_not_silently_adjusted(self):
        for field,value in [('reserved_qty',1),('serial_count',2),('virtual_content',1),('loose_tag','LOOSE')]:
            with self.subTest(field=field):
                self.data[HU]['S'][field]=value
                self.data[HU]['S'].available_qty=10-float(self.data[HU]['S'].reserved_qty)
                self.load();self.choose(8)
                with self.assertRaises(ValueError):self.review()
                self.data[HU]['S'][field]=0 if field!='loose_tag' else None
    def test_upward_count_requires_erp_trace_and_certificate_coverage(self):
        self.data[HU]['S'].current_qty=5;self.data[HU]['S'].available_qty=5;self.load();self.choose(8);self.review();self.apply()
        self.assertEqual(self.data[HU]['S'].current_qty,8)
    def test_upward_count_cannot_exceed_original_trace(self):
        self.choose(11)
        with self.assertRaisesRegex(ValueError,'original trace'):self.review()
    def test_upward_count_cannot_mint_certificate_coverage(self):
        self.data[HU]['S'].current_qty=5;self.data[HU]['S'].available_qty=5;self.load();self.choose(8)
        self.certificates._available_certificate_qty.return_value=6;self.certificates._available_certificate_qty.side_effect=None
        with self.assertRaisesRegex(ValueError,'coverage'):self.review()
    def test_nonfinite_negative_and_fractional_whole_uom_counts_reject(self):
        for qty in (-1,'nan','inf'):
            self.choose(qty)
            with self.assertRaises(ValueError):self.review()
        self.whole=True;self.choose(2.5)
        with self.assertRaisesRegex(ValueError,'whole'):self.review()
    def test_audit_failure_rolls_back_all_tag_and_ledger_changes(self):
        self.transfer(qty=6);self.review();before=copy.deepcopy(self.data);self.fail_audit=True
        with self.assertRaisesRegex(ValueError,'Audit unavailable'):self.apply()
        self.assertEqual(self.data,before);self.assertFalse(self.service._WRITE.get())
    def test_native_saves_cannot_forge_applied_state_or_snapshots(self):
        doc=self.doc(DT,'REC1');doc.state='Applied'
        with self.assertRaisesRegex(ValueError,'controlled'):doc.save()
        doc=self.doc(DT,'REC1');doc.lines[0].before_qty=900
        with self.assertRaisesRegex(ValueError,'snapshots'):doc.save()
    def test_edit_after_review_clears_review_and_applied_records_are_immutable(self):
        self.choose(8);self.review();doc=self.doc(DT,'REC1');doc.lines[0].verified_qty=7;doc.save()
        self.assertEqual(self.data[DT]['REC1'].state,'Draft');self.assertFalse(self.data[DT]['REC1'].review_hash)
        self.review();self.apply();doc=self.doc(DT,'REC1');doc.reason='Edit'
        with self.assertRaisesRegex(ValueError,'immutable'):doc.save()
    def test_native_float_roundtrip_keeps_review_and_apply_stable(self):
        self.choose(8);self.review();self.data[DT]['REC1'].lines[0].verified_qty=8.0;self.apply()
        self.assertEqual(self.data[HU]['S'].current_qty,8)
    def test_browser_datetime_text_can_save_verified_counts_then_review_and_apply_once(self):
        self.data[DT]['REC1'].loaded_on=dt.datetime(2026,12,14,12,0,0,123456)
        stock=self.stock_snapshot();tags=copy.deepcopy(self.data[HU]);ledger=copy.deepcopy(self.data[base.LEDGER])
        doc=self.browser_document();self.assertIsInstance(doc.loaded_on,str)
        doc.lines[0].selected=1;doc.lines[0].verified_qty=5;doc.save()
        self.assertEqual(self.data[HU],tags);self.assertEqual(self.data[base.LEDGER],ledger)
        self.assertEqual(self.data[DT]['REC1'].state,'Draft')
        self.review();self.apply();self.apply()
        self.assertEqual(self.data[HU]['S'].current_qty,5);self.assertEqual(len(self.data[base.LEDGER]),1)
        self.assertEqual(self.stock_snapshot(),stock)

    def test_unchanged_browser_save_preserves_review_and_input_change_invalidates_it(self):
        self.choose(8);self.review();key=self.data[DT]['REC1'].review_hash
        doc=self.browser_document();self.assertIsInstance(doc.reviewed_on,str);doc.save()
        self.assertEqual(self.data[DT]['REC1'].state,'Reviewed');self.assertEqual(self.data[DT]['REC1'].review_hash,key)
        doc=self.browser_document();doc.lines[0].verified_qty=7;doc.save()
        self.assertEqual(self.data[DT]['REC1'].state,'Draft');self.assertFalse(self.data[DT]['REC1'].review_hash)
        self.assertFalse(self.data[DT]['REC1'].reviewed_on)
        with self.assertRaises(ValueError):self.apply(key)

    def test_equivalent_datetime_formats_preserve_exact_microseconds(self):
        for text in ('2026-12-14 12:01:02.123456','2026-12-14T12:01:02.123456'):
            for field in self.service.DATETIME_FACTS:
                with self.subTest(field=field,text=text):
                    self.assertEqual(self.service._controlled_value(field,text),dt.datetime(2026,12,14,12,1,2,123456))

    def test_forged_or_invalid_timestamps_still_fail_without_stock_or_audit_changes(self):
        self.choose(8);self.review();before=copy.deepcopy(self.data)
        for field in ('loaded_on','reviewed_on','applied_on'):
            for value in ('not a timestamp','2026-12-01 12:00:00.000001','2026-12-01 12:00:00+00:00',True,42,{'unexpected':'object'},['2026-12-01 12:00:00']):
                doc=self.browser_document();doc[field]=value
                with self.subTest(field=field,value=value),self.assertRaisesRegex(ValueError,'facts are controlled'):doc.save()
                self.assertEqual(self.data,before)
        with patch.dict(self.service._controlled_value.__globals__,{'get_datetime':lambda value:None}):
            with self.assertRaisesRegex(ValueError,'facts are controlled'):
                self.service._controlled_value('applied_on','2026-12-01 12:00:00')

    def test_browser_edit_cannot_forge_other_controlled_facts_or_loaded_snapshots(self):
        self.choose(8);self.review();before=copy.deepcopy(self.data)
        for field,value in [('state','Applied'),('review_hash','forged'),('review_json','{}'),('balance_json','[]'),('applied_operator','OTHER'),('applied_by','Administrator')]:
            doc=self.browser_document();doc[field]=value
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,'facts are controlled'):doc.save()
        doc=self.browser_document();doc.lines[0].before_qty=999
        with self.assertRaisesRegex(ValueError,'snapshots cannot be edited'):doc.save()
        self.assertEqual(self.data,before)

    def test_datetime_fix_keeps_native_permissions_supervisor_checks_and_applied_immutability(self):
        self.denied.add(('Company','TEST','read'))
        with self.assertRaises(PermissionError):self.browser_document().save()
        self.denied.clear();self.profile.kanban_role='Operator'
        with self.assertRaises(PermissionError):self.review()
        self.profile.kanban_role='Supervisor';self.choose(8);self.review();self.apply()
        doc=self.browser_document();doc.reason='change after apply'
        with self.assertRaisesRegex(ValueError,'immutable'):doc.save()
    def test_reload_replaces_stale_snapshots_and_clears_old_review(self):
        self.choose(8);self.review();self.data[HU]['S'].current_qty=9;self.data[HU]['S'].available_qty=9;self.load()
        self.assertEqual(self.data[DT]['REC1'].state,'Draft');self.assertEqual(self.data[DT]['REC1'].lines[0].before_qty,9)
        self.assertFalse(self.data[DT]['REC1'].lines[0].selected)
    def test_zero_count_on_relocation_cannot_consume_transfer_capacity(self):
        self.transfer();self.choose(0,destination='DEST',entry='SE1',detail='SED1')
        with self.assertRaisesRegex(ValueError,'positive quantity'):self.review()
    def test_cancellation_of_claimed_transfer_is_protected(self):
        self.transfer();entry=self.doc('Stock Entry','SE1');self.service.protect_transfer_cancellation(entry)
        self.review();self.apply()
        with self.assertRaisesRegex(ValueError,'supports tag relocation'):self.service.protect_transfer_cancellation(entry)
    def test_bundle_stock_is_counted_without_double_counting_direct_ledger(self):
        self.erp[('TEST','STORE','PRODUCT','BATCH')]={};self.bundled[('TEST','STORE','PRODUCT','BATCH')]={'CERTSET':10};self.choose(8)
        self.assertEqual(json.loads(self.review().review_json)['balances'][0]['erp_qty'],10)
    def test_bundle_transfer_capacity_is_for_exact_batch(self):
        self.transfer();self.data['Stock Entry']['SE1']['items'][0].serial_and_batch_bundle='BUNDLE'
        self.data['Serial and Batch Bundle']['BUNDLE']=Row(doctype='Serial and Batch Bundle',name='BUNDLE',item_code='PRODUCT',entries=[Row(batch_no='BATCH',qty=-6,serial_no=None),Row(batch_no='OTHER',qty=-4,serial_no=None)])
        with self.assertRaisesRegex(ValueError,'insufficient'):self.review()
    def test_foreign_or_disabled_destination_cannot_be_used(self):
        self.choose(8,destination='FOREIGN')
        with self.assertRaisesRegex(ValueError,'Company'):self.review()
        self.choose(8,destination='DEST');self.data['Warehouse']['DEST'].disabled=1
        with self.assertRaisesRegex(ValueError,'active'):self.review()
    def test_new_scan_can_add_one_existing_tag_without_duplicate_rows(self):
        self.load(scan_value='S');self.assertEqual(len(self.data[DT]['REC1'].lines),1)
    def test_noop_count_is_audited_without_quantity_movement(self):
        self.choose(10);self.review();self.apply();self.assertFalse(self.data[base.LEDGER]);self.assertEqual(len(self.data[base.EVENT]),1)
    def test_initial_load_exposes_tagged_excess_before_any_count_is_entered(self):
        self.erp[('TEST','STORE','PRODUCT','BATCH')]={'CERTSET':6};self.load()
        balance=json.loads(self.data[DT]['REC1'].balance_json)[0]
        self.assertEqual((balance['erp_qty'],balance['tagged_qty'],balance['tagged_excess']),(6,10,4))
    def test_nonstock_item_and_corrupted_other_tag_cannot_mask_a_shortage(self):
        self.choose(8);self.data['Item']['PRODUCT'].is_stock_item=0
        with self.assertRaisesRegex(ValueError,'physical ERP Stock'):self.review()
        self.data['Item']['PRODUCT'].is_stock_item=1;self.h.stock('T',-10)
        with self.assertRaises(ValueError):self.review()
    def test_kanban_controlled_transfer_is_rejected(self):
        self.transfer();self.data['Stock Entry']['SE1'].cfg_movement_manifest='MAN1'
        with self.assertRaisesRegex(ValueError,'outside a Kanban'):self.review()
    def test_missing_read_permission_on_posted_transfer_is_not_bypassed(self):
        self.transfer();self.denied.add(('Stock Entry','SE1','read'))
        with self.assertRaises(PermissionError):self.review()
    def test_unselected_prior_line_does_not_claim_evidence(self):
        self.transfer();self.data[DT]['PRIOR']=Row(doctype=DT,name='PRIOR',state='Applied',lines=[Row(name='IGNORED',selected=0,verified_qty=10,transfer_stock_entry='SE1',transfer_detail='SED1',batch_no='BATCH')])
        self.review();self.apply();self.assertEqual(self.data[HU]['S'].current_warehouse,'DEST')
    def test_erp_queries_keep_company_batch_and_bundle_boundaries(self):
        self.choose(8);self.review()
        queries=[(q,a) for q,a in self.queries if 'from `tabStock Ledger Entry`' in q]
        self.assertTrue(queries)
        for query,args in queries:
            self.assertIn('sle.company=%s',query);self.assertIn('sle.warehouse=%s',query)
            self.assertIn('sle.item_code=%s',query);self.assertIn('is_cancelled',query);self.assertIn('for update',query)
            self.assertEqual(args[:4],('TEST','STORE','PRODUCT','BATCH'))
            self.assertEqual(args[4:],(dt.date(2026,12,1),dt.date(2026,12,1),dt.time(12)))
            self.assertIn('sle.posting_time <= %s',query)
        direct=[q for q,a in queries if 'join `tabSerial and Batch Entry`' not in q]
        self.assertTrue(all("ifnull(sle.serial_and_batch_bundle, '')=''" in q for q in direct))
    def test_no_batch_and_disabled_certificate_dimension_use_the_same_erp_scope(self):
        self.dimension=None;self.data[HU]['S'].batch_no=None
        self.erp={('TEST','STORE','PRODUCT',''):{'':10}}
        self.load();self.choose(7);self.review();self.apply()
        self.assertEqual(self.data[HU]['S'].current_qty,7);self.assertIsNone(self.data[HU]['S'].batch_no)
    def test_unbatched_ledger_reset_allows_verified_zero_once_without_an_erp_correction(self):
        self.data[HU]['S'].update(batch_no=None,current_qty=600,available_qty=600,original_qty=600,process_certificate_set=None)
        self.erp={('TEST','STORE','PRODUCT',''):{'':-603}}
        self.closing={('TEST','STORE','PRODUCT',''):0}
        self.load()
        comparison=json.loads(self.data[DT]['REC1'].balance_json)[0]
        self.assertEqual((comparison['erp_qty'],comparison['tagged_qty'],comparison['tagged_excess']),(0,600,600))
        stock=self.stock_snapshot();self.choose(0);self.review();self.apply();self.apply()
        self.assertEqual(self.data[HU]['S'].current_qty,0);self.assertEqual(self.data[HU]['S'].identity_state,'Empty')
        self.assertEqual(len(self.data[base.LEDGER]),1);self.assertEqual(self.stock_snapshot(),stock)
    def test_genuine_negative_unbatched_erp_closing_balance_still_blocks_zero(self):
        self.data[HU]['S'].update(batch_no=None,process_certificate_set=None)
        self.erp={('TEST','STORE','PRODUCT',''):{'':-603}}
        self.closing={('TEST','STORE','PRODUCT',''):-3}
        self.load();self.choose(0)
        with self.assertRaisesRegex(ValueError,'ERP -3'):self.review()
        self.assertFalse(self.data[base.LEDGER])
    def test_unbatched_zero_erp_accepts_only_decrease_with_visible_remaining_excess(self):
        self.data[HU]['S'].update(batch_no=None,process_certificate_set=None)
        self.erp={('TEST','STORE','PRODUCT',''):{'':20}}
        self.closing={('TEST','STORE','PRODUCT',''):0}
        self.load();self.choose(10)
        with self.assertRaisesRegex(ValueError,'ERP 0'):self.review()
        self.assertFalse(self.data[base.LEDGER])
        self.choose(1);result=json.loads(self.review().review_json)
        balance=result['balances'][0]
        self.assertEqual((balance['erp_qty'],balance['tagged_after'],balance['tag_excess_after']),(0,1,1))
        self.assertTrue(result['has_remaining_excess'])
        self.apply();self.assertEqual(self.data[HU]['S'].current_qty,1)
    def test_reason_and_explicit_tag_selection_are_required(self):
        with self.assertRaisesRegex(ValueError,'Select affected'):self.review()
        self.choose(8);self.data[DT]['REC1'].reason=' '
        with self.assertRaisesRegex(ValueError,'reason'):self.review()
    def test_stale_transfer_after_review_blocks_before_any_tag_ledger(self):
        self.transfer();self.review();self.data['Stock Entry']['SE1'].docstatus=2
        with self.assertRaises(ValueError):self.apply()
        self.assertFalse(self.data[base.LEDGER])
    def test_actual_parent_and_child_controllers_preserve_applied_audit(self):
        from cfg_kanban.tests.test_vehicle_overview import load
        self.f.flags=Row(in_uninstall=False)
        parent=load('cfg_kanban/doctype/cfg_kanban_stock_tag_reconciliation/cfg_kanban_stock_tag_reconciliation.py',dict(Document=Row))['CFGKanbanStockTagReconciliation']
        child=load('cfg_kanban/doctype/cfg_kanban_stock_tag_reconciliation_line/cfg_kanban_stock_tag_reconciliation_line.py',dict(Document=Row,frappe=self.f))['CFGKanbanStockTagReconciliationLine']
        self.data[DT]['REC1'].state='Applied'
        import sys
        with patch.dict(sys.modules,{'frappe':self.f,'cfg_kanban.services.stock_tag_reconciliation':self.service}):
            with self.assertRaisesRegex(ValueError,'cannot be deleted'):parent(state='Applied').on_trash()
            with self.assertRaisesRegex(ValueError,'immutable'):child(parent='REC1').validate()
            with self.assertRaisesRegex(ValueError,'audit evidence'):child(parent='REC1').on_trash()
        schema=json.loads((base.ROOT/'cfg_kanban/doctype/cfg_kanban_handling_unit/cfg_kanban_handling_unit.json').read_text())
        self.assertTrue(set(self.service.SNAPSHOT).issubset({r['fieldname'] for r in schema['fields']}))
    def test_warehouse_load_and_link_selection_need_no_physical_scan(self):
        resolver=Mock(side_effect=AssertionError('Physical scan must not be required'))
        with patch.dict(self.service.load_tags.__globals__,{'resolve_logistics_scan':resolver}):
            self.load();self.load(tag_name='S')
        resolver.assert_not_called();self.assertEqual(len(self.data[DT]['REC1'].lines),1)
        self.assertEqual(json.loads(self.data[DT]['REC1'].balance_json)[0]['erp_qty'],10)
    def test_missing_physical_tag_can_be_loaded_by_record_and_zeroed(self):
        self.erp[('TEST','STORE','PRODUCT','BATCH')]={'CERTSET':0}
        self.load(tag_name='S');self.choose(0);self.review();self.apply()
        self.assertEqual((self.data[HU]['S'].current_qty,self.data[HU]['S'].identity_state),(0,'Empty'))
    def test_delete_draft_row_preserves_all_stock_and_clears_review(self):
        self.h.stock('T',4,original_qty=4);self.erp[('TEST','STORE','PRODUCT','BATCH')]={'CERTSET':14};self.load()
        self.choose(8);self.review();stock=copy.deepcopy(self.data[HU]);erp=self.stock_snapshot()
        doc=self.doc(DT,'REC1');doc.lines=[r for r in doc.lines if r.handling_unit!='T'];doc.save()
        self.assertEqual(self.data[HU],stock);self.assertEqual(self.stock_snapshot(),erp)
        self.assertFalse(self.data[base.LEDGER]);self.assertFalse(self.data[base.EVENT])
        self.assertEqual(self.data[DT]['REC1'].state,'Draft');self.assertFalse(self.data[DT]['REC1'].review_hash)
    def test_remove_then_add_from_selector_keeps_other_entered_counts(self):
        self.h.stock('T',4,original_qty=4);self.load();self.choose(6)
        doc=self.doc(DT,'REC1');doc.lines=[r for r in doc.lines if r.handling_unit!='T'];doc.save()
        self.load(tag_name='T');self.load(tag_name='T')
        rows=self.data[DT]['REC1'].lines;self.assertEqual(len(rows),2)
        self.assertEqual(next(r for r in rows if r.handling_unit=='S').verified_qty,6)
        self.assertEqual(next(r for r in rows if r.handling_unit=='T').before_qty,4)
    def test_clear_last_row_resets_loaded_facts_without_touching_tags(self):
        self.choose(8);self.review();stock=copy.deepcopy(self.data[HU]);doc=self.doc(DT,'REC1')
        doc.lines=[];doc.save();stored=self.data[DT]['REC1']
        self.assertEqual(stored.state,'Draft');self.assertFalse(stored.loaded_on);self.assertFalse(stored.balance_json)
        self.assertFalse(stored.review_hash);self.assertFalse(stored.review_json);self.assertEqual(self.data[HU],stock)
        doc=self.doc(DT,'REC1');doc.warehouse='DEST';doc.save()
        self.assertEqual(self.data[DT]['REC1'].warehouse,'DEST')
    def test_removing_tag_does_not_hide_it_from_the_scope_balance(self):
        self.h.stock('T',10,original_qty=10);self.erp[('TEST','STORE','PRODUCT','BATCH')]={'CERTSET':15};self.load()
        self.choose(10);doc=self.doc(DT,'REC1');doc.lines=[r for r in doc.lines if r.handling_unit!='T'];doc.save()
        self.assertEqual(json.loads(self.data[DT]['REC1'].balance_json)[0]['tagged_qty'],20)
        with self.assertRaisesRegex(ValueError,'exceeds ERP'):self.review()
        self.choose(5);self.review();self.apply();self.assertEqual(self.data[HU]['T'].current_qty,10)
    def test_list_edits_cannot_forge_new_or_duplicate_rows_or_snapshots(self):
        for change in ('new','duplicate','snapshot'):
            with self.subTest(change=change):
                doc=self.doc(DT,'REC1')
                if change=='new':
                    row=copy.deepcopy(doc.lines[0]);row.name='FORGED';doc.lines.append(row)
                elif change=='duplicate':doc.lines.append(copy.deepcopy(doc.lines[0]))
                else:doc.lines[0].snapshot_hash='FORGED'
                with self.assertRaises(ValueError):doc.save()
        self.assertFalse(self.data[base.LEDGER])
    def test_applied_list_cannot_be_cleared_or_added_to(self):
        self.choose(8);self.review();self.apply();before=copy.deepcopy(self.data)
        doc=self.doc(DT,'REC1');doc.lines=[]
        with self.assertRaisesRegex(ValueError,'immutable'):doc.save()
        with self.assertRaisesRegex(ValueError,'already been applied'):self.load(tag_name='S')
        self.assertEqual(self.data,before)
    def test_manual_tag_selection_keeps_native_scope_permissions_and_item_filter(self):
        self.h.stock('T',4);self.data[HU]['T'].current_warehouse='DEST'
        with self.assertRaisesRegex(ValueError,'outside this Company / Warehouse'):self.load(tag_name='T')
        self.denied.add((HU,'S','write'))
        with self.assertRaises(PermissionError):self.load(tag_name='S')
        self.denied.clear();self.h.stock('OTHER',4);self.data[HU]['OTHER'].item_code='OTHER-ITEM'
        with self.assertRaisesRegex(ValueError,'Item filter'):self.load(tag_name='OTHER')
    def test_tag_id_and_scan_cannot_select_different_tags_in_one_request(self):
        with self.assertRaisesRegex(ValueError,'one Stock Tag'):self.load(tag_name='S',scan_value='S')
    def test_clear_last_row_resets_comparison_review_and_unlocks_draft_scope(self):
        self.choose(8);self.review();stock=copy.deepcopy(self.data[HU])
        doc=self.doc(DT,'REC1');doc.lines=[];doc.save()
        cleared=self.data[DT]['REC1'];self.assertEqual(cleared.state,'Draft')
        self.assertFalse(cleared.review_hash);self.assertFalse(cleared.review_json)
        self.assertFalse(cleared.balance_json);self.assertFalse(cleared.loaded_on)
        self.assertEqual(self.data[HU],stock);self.assertFalse(self.data[base.LEDGER])
        doc=self.doc(DT,'REC1');doc.warehouse='DEST';doc.save()
        self.assertEqual(self.data[DT]['REC1'].warehouse,'DEST')
    def test_absent_physical_tag_is_loaded_from_kanban_and_zeroed_without_a_scan(self):
        self.erp[('TEST','STORE','PRODUCT','BATCH')]={'CERTSET':0}
        resolver=Mock(side_effect=AssertionError('No physical tag is present to scan'))
        with patch.dict(self.service.load_tags.__globals__,{'resolve_logistics_scan':resolver}):
            self.load()
            self.assertEqual(json.loads(self.data[DT]['REC1'].balance_json)[0]['tagged_excess'],10)
            self.choose(0);self.review();self.apply()
        resolver.assert_not_called();self.assertEqual(self.data[HU]['S'].current_qty,0)
        self.assertEqual(self.data[HU]['S'].identity_state,'Empty')
        self.assertEqual(self.erp[('TEST','STORE','PRODUCT','BATCH')]['CERTSET'],0)
    def test_removed_tag_can_be_added_back_without_discarding_other_counts(self):
        self.h.stock('T',4,original_qty=4);self.erp[('TEST','STORE','PRODUCT','BATCH')]={'CERTSET':14};self.load()
        self.choose(2,tag='T');doc=self.doc(DT,'REC1');doc.lines=[r for r in doc.lines if r.handling_unit!='S'];doc.save()
        kept=copy.deepcopy(self.data[DT]['REC1'].lines[0]);self.load(tag_name='S')
        self.assertEqual(next(r for r in self.data[DT]['REC1'].lines if r.handling_unit=='T'),kept)
        self.assertEqual(len({r.name for r in self.data[DT]['REC1'].lines}),2)
        self.review();self.apply();self.assertEqual(self.data[HU]['S'].current_qty,10)
        self.assertEqual(self.data[HU]['T'].current_qty,2)
    def test_transfer_choice_helper_returns_actual_posted_rows(self):
        self.transfer();result=self.service.transfer_rows('REC1','SE1','PRODUCT','DEST')
        self.assertEqual(result[0]['value'],'SED1')

class TestERPClosingBalances(unittest.TestCase):
    """Execute the actual read SQL against ledger rows; MariaDB locks remain live checks."""
    def setUp(self):
        import sqlite3
        self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row
        self.addCleanup(self.db.close)
        self.db.execute('''create table `tabStock Ledger Entry` (
            name text primary key, company text, warehouse text, item_code text,
            posting_date text, posting_time text, creation text, voucher_type text,
            voucher_no text, actual_qty real, qty_after_transaction real,
            batch_no text, serial_and_batch_bundle text, is_cancelled integer,
            cfg_process_certificate_set text)''')
        self.db.execute('create table `tabSerial and Batch Entry` (name text, parent text, batch_no text, qty real)')
        self.db.execute('create table `tabBin` (name text, item_code text, warehouse text)')
        self.db.execute("insert into `tabBin` values ('BIN', 'NB1,5KG', 'F02 - FZD')")
        self.scope=('Wasilah FZD Trading Sdn Bhd','F02 - FZD','NB1,5KG','')
        self.flags=Row(has_batch_no=0,has_serial_no=0)
        self.fields={'batch_no','serial_and_batch_bundle','is_cancelled','cfg_process_certificate_set'}
        self.queries=[];self.sequence=0;self.now=dt.datetime(2026,12,14,17,0,0,100000)
        def throw(message,*args):raise ValueError(message)
        f=Row(get_meta=lambda name:Row(has_field=lambda field:field in self.fields),throw=throw,
            db=Row(sql=self.sql,get_value=lambda doctype,name,fields,**kw:self.flags))
        self.service=base.functions('services/stock_tag_reconciliation.py',None,dict(frappe=f,
            math=math,json=json,hashlib=__import__('hashlib'),ContextVar=ContextVar,datetime=dt.datetime,
            cint=lambda v:int(v or 0),flt=lambda v:float(v or 0),now_datetime=lambda:self.now,
            get_datetime=lambda v:v if isinstance(v,dt.datetime) else dt.datetime.fromisoformat(v)))

    def sql(self,query,params=(),as_dict=False):
        import re
        self.assertTrue(query.lstrip().lower().startswith('select'))
        self.assertIn('for update',query.lower())
        self.queries.append((query,params))
        adapted=[]
        for value in params:
            if isinstance(value,dt.time):value=value.isoformat(timespec='microseconds')
            elif isinstance(value,(dt.date,dt.datetime)):value=value.isoformat()
            adapted.append(value)
        statement=re.sub(r'\s+for update\b','',query,flags=re.IGNORECASE).replace('%s','?')
        rows=self.db.execute(statement,adapted).fetchall()
        return [Row(dict(row)) for row in rows] if as_dict else [tuple(row) for row in rows]

    def add(self,qty,closing,when='2026-12-14 12:00:00',**values):
        self.sequence+=1;moment=dt.datetime.fromisoformat(when)
        row=dict(name='SLE-'+str(self.sequence).zfill(4),company=self.scope[0],warehouse=self.scope[1],
            item_code=self.scope[2],posting_date=moment.date().isoformat(),
            posting_time=moment.time().isoformat(timespec='microseconds'),
            creation=(moment+dt.timedelta(microseconds=self.sequence)).isoformat(' '),
            voucher_type='Stock Entry',voucher_no='STE-'+str(self.sequence),actual_qty=qty,
            qty_after_transaction=closing,batch_no=None,serial_and_batch_bundle=None,
            is_cancelled=0,cfg_process_certificate_set=None)
        row.update(values);columns=','.join(row)
        self.db.execute('insert into `tabStock Ledger Entry` ('+columns+') values ('+','.join('?' for value in row)+')',list(row.values()))
        return row['name']

    def balances(self,scope=None,dimension='cfg_process_certificate_set'):
        return self.service._erp_quantities(scope or self.scope,dimension)

    def test_reported_minus_603_history_uses_zero_closing_balance_and_shows_excess_600(self):
        self.add(1123,1123,'2022-11-29 12:00:00')
        self.add(0,1726,'2022-11-30 17:00:00',voucher_type='Stock Reconciliation',voucher_no='MAT-RECO-00024-1')
        self.add(-1726,0,'2022-12-01 12:00:00')
        self.add(1000,1000,'2026-12-10 17:14:05.882584',voucher_no='MAT-STE-16783')
        self.add(-1000,0,'2026-12-14 11:22:41.494230',voucher_type='Delivery Note',voucher_no='MAT-DN-27360-1')
        self.assertEqual(self.db.execute('select sum(actual_qty) from `tabStock Ledger Entry`').fetchone()[0],-603)
        before=list(self.db.execute('select * from `tabStock Ledger Entry`'))
        self.assertEqual(self.balances(),{'':0})
        self.assertEqual(self.balances(dimension=None),{'':0})
        with patch.dict(self.service._loaded_balances.__globals__,{
                '_dimension':lambda:'cfg_process_certificate_set',
                '_scope_units':lambda scope:[Row(process_certificate_set=None,current_qty=600)]}):
            rows=self.service._loaded_balances(Row(company=self.scope[0],warehouse=self.scope[1],
                lines=[Row(item_code=self.scope[2],batch_no=None)]))
        self.assertEqual((rows[0]['erp_qty'],rows[0]['tagged_qty'],rows[0]['tagged_excess']),(0,600,600))
        self.assertEqual(list(self.db.execute('select * from `tabStock Ledger Entry`')),before)

    def test_posting_creation_order_cancellations_future_rows_and_scope_are_respected(self):
        self.add(10,10,'2026-12-14 12:00:00')
        self.add(-3,7,'2026-12-14 12:00:00')
        self.add(100,107,'2026-12-14 13:00:00',is_cancelled=1)
        self.add(-8,-1,'2026-12-14 18:00:00')
        self.add(900,900,'2026-12-14 15:00:00',company='OTHER COMPANY')
        self.add(900,900,'2026-12-14 15:00:00',warehouse='OTHER WAREHOUSE')
        self.add(900,900,'2026-12-14 15:00:00',item_code='OTHER ITEM')
        self.assertEqual(self.balances(),{'':7})
        self.add(1,8,self.now.isoformat(' '))
        self.assertEqual(self.balances(),{'':8})
        self.assertTrue(all(self.scope[0] in args and self.scope[1] in args and self.scope[2] in args for query,args in self.queries))

    def test_real_negative_or_missing_ledger_is_not_fabricated_as_positive_stock(self):
        self.assertEqual(self.balances(),{'':0})
        self.add(-3,-3)
        self.assertEqual(self.balances(),{'':-3})

    def test_batched_and_serial_scopes_do_not_borrow_whole_item_closing_quantity(self):
        self.flags.has_batch_no=1
        self.add(4,4,batch_no='LOT-A');self.add(6,10,batch_no='LOT-B')
        self.assertEqual(self.balances((*self.scope[:3],'LOT-A')),{'':4})
        self.assertEqual(self.balances((*self.scope[:3],'LOT-B')),{'':6})
        self.assertEqual(self.balances(),{})
        self.flags.has_batch_no=0;self.flags.has_serial_no=1
        self.add(3,99)
        self.assertEqual(self.balances(),{'':3})

    def test_legacy_batch_and_bundle_history_keep_exact_scope_and_no_double_counting(self):
        self.add(4,4,batch_no='LOT-A')
        self.add(6,10,serial_and_batch_bundle='BUNDLE')
        self.db.execute("insert into `tabSerial and Batch Entry` values ('B1','BUNDLE','LOT-B',6)")
        self.add(2,12)
        # Even inconsistent legacy Item flags must not borrow the other Batch's stock.
        self.assertEqual(self.balances(),{'':2})
        self.assertEqual(self.balances((*self.scope[:3],'LOT-A')),{'':4})
        self.assertEqual(self.balances((*self.scope[:3],'LOT-B')),{'':6})

    def test_explicit_certificate_stock_stays_separate_when_totals_match_closing(self):
        self.add(5,5,cfg_process_certificate_set='CERT-A')
        self.add(7,12,cfg_process_certificate_set='CERT-B')
        self.add(2,14)
        self.assertEqual(self.balances(),{'CERT-A':5,'CERT-B':7,'':2})
        self.add(-2,12,'2026-12-14 13:00:00',cfg_process_certificate_set='CERT-A')
        self.assertEqual(self.balances(),{'CERT-A':3,'CERT-B':7,'':2})
        self.add(-10,2,'2026-12-14 14:00:00',cfg_process_certificate_set='CERT-B')
        self.assertEqual(self.balances(),{'CERT-A':3,'CERT-B':-3,'':2})

    def test_unresolved_snapshot_keeps_real_closing_and_raw_certificate_history_separate(self):
        self.add(5,5,cfg_process_certificate_set='CERT-A')
        self.add(0,2,'2026-12-14 13:00:00',voucher_type='Stock Reconciliation')
        before=list(self.db.execute('select * from `tabStock Ledger Entry`'))
        comparison=self.service._erp_comparison(self.scope,'cfg_process_certificate_set')
        self.assertEqual(comparison['closing_qty'],2)
        self.assertEqual(comparison['quantities'],{'CERT-A':5,'':0})
        self.assertIn('certificate movement totals differ',comparison['allocation_warning'])
        with patch.dict(self.service._loaded_balances.__globals__,{
                '_dimension':lambda:'cfg_process_certificate_set',
                '_scope_units':lambda scope:[Row(process_certificate_set='CERT-A',current_qty=5)]}):
            rows=self.service._loaded_balances(Row(company=self.scope[0],warehouse=self.scope[1],
                lines=[Row(item_code=self.scope[2],batch_no=None)]))
        total=next(row for row in rows if row.get('is_scope_total'))
        self.assertEqual((total['erp_qty'],total['tagged_qty'],total['tagged_excess']),(2,5,3))
        self.assertTrue(all(row['erp_qty'] is None for row in rows if not row.get('is_scope_total')))
        self.assertEqual(list(self.db.execute('select * from `tabStock Ledger Entry`')),before)
    def test_nonfinite_certificate_movement_is_still_an_error_not_an_allocation_warning(self):
        self.add(float('inf'),1,cfg_process_certificate_set='CERT-A')
        with self.assertRaisesRegex(ValueError,'movement quantity is invalid'):
            self.service._erp_comparison(self.scope,'cfg_process_certificate_set')

    def test_global_reset_cannot_guess_which_live_certificate_lost_quantity(self):
        self.add(5,5,cfg_process_certificate_set='CERT-A')
        self.add(0,0,'2026-12-14 13:00:00',voucher_type='Stock Reconciliation')
        with self.assertRaisesRegex(ValueError,'certificate movement totals differ'):self.balances()

    def test_consumed_certificate_buckets_do_not_prevent_unassigned_closing_reset(self):
        self.add(5,5,cfg_process_certificate_set='CERT-A')
        self.add(-5,0,'2026-12-14 13:00:00',cfg_process_certificate_set='CERT-A')
        self.add(-603,0,'2026-12-14 14:00:00',voucher_type='Stock Reconciliation')
        self.assertEqual(self.balances(),{'CERT-A':0,'':0})

    def test_future_bundled_movement_is_excluded_by_the_same_asof_window(self):
        self.flags.has_batch_no=1
        self.add(4,4,batch_no='LOT-A')
        self.add(-3,1,'2026-12-14 18:00:00',serial_and_batch_bundle='FUTURE')
        self.db.execute("insert into `tabSerial and Batch Entry` values ('F','FUTURE','LOT-A',-3)")
        self.assertEqual(self.balances((*self.scope[:3],'LOT-A')),{'':4})

    def test_invalid_closing_quantity_fails_closed(self):
        self.add(3,None)
        with self.assertRaisesRegex(ValueError,'closing quantity is missing'):self.balances()
        self.db.execute('update `tabStock Ledger Entry` set qty_after_transaction=?',(float('inf'),))
        with self.assertRaisesRegex(ValueError,'closing quantity is invalid'):self.balances()


if __name__=='__main__':unittest.main()
