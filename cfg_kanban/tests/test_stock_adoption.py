"""Offline API/accounting fixtures for old/new ERPNext batch signatures.

These execute the actual adoption endpoints with a normal Stock Adoption actor.
They are not native Bench/site acceptance or a replacement for that checklist.
"""
import copy
import datetime
import functools
import hashlib
import importlib.util
import inspect
import json
from pathlib import Path
import sqlite3
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
ITEM = 'KANBAN_CENDOL_RW1'
WAREHOUSE = 'F02 - FZD'
BATCH = 'CDL-26-10-28-005'
TODAY = '2026-12-26'


class Row(dict):
    __getattr__ = dict.get
    __setattr__ = dict.__setitem__

    def as_dict(self):
        return dict(self)


class StockAdoptionTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:'); self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        for table in ('legacy', 'bundled'):
            self.db.execute('create table '+table+' (item text, warehouse text, batch text, qty real, posting_date text, is_cancelled integer)')
        self.db.execute('create table reservations (kind text, item text, warehouse text, batch text, qty real)')
        self.records = {}; self.batch_calls = []; self.physical_calls = []; self.events = []; self.locks = []
        self.profile = Row(employee='EMP',kanban_role='Operator',can_override=0,
            responsibilities=[Row(responsibility='Stock Adoption')])
        self.session = Row(name='SESSION', terminal_user='stock-terminal')
        self.items = {ITEM:Row(item_name='Cendol raw',stock_uom='Nos',is_stock_item=1,has_batch_no=1,has_serial_no=0),
            'UNBATCHED':Row(item_name='Unbatched',stock_uom='Nos',is_stock_item=1,has_batch_no=0,has_serial_no=0)}
        self.batch_items = {BATCH:ITEM,'OTHER-BATCH':ITEM,'WRONG-ITEM-BATCH':'OTHER-ITEM'}
        self.bins = {(ITEM,WAREHOUSE):165,('UNBATCHED',WAREHOUSE):45}
        self.warehouses = {WAREHOUSE:'CO','OTHER-WAREHOUSE':'CO'}
        self.tagged('OLD',35)
        self.tagged('OTHER-BATCH-TAG',50,batch='OTHER-BATCH')
        self.tagged('OTHER-WH-TAG',60,warehouse='OTHER-WAREHOUSE')
        self.stock(30,'legacy'); self.stock(15,'bundled')
        self.stock(120,'bundled',batch='OTHER-BATCH'); self.stock(70,'legacy',warehouse='OTHER-WAREHOUSE')
        self.stock(900,'legacy',cancelled=1); self.stock(321,'bundled',date='2026-12-27')
        self.reserve(5)
        fake = self.f = types.ModuleType('frappe')
        fake._dict=Row; fake._=lambda message:message; fake.PermissionError=PermissionError
        fake.session=Row(user='stock-terminal');fake.whitelist=lambda *a,**kw:lambda fn:fn
        fake.throw=lambda message,*a,**kw:(_ for _ in ()).throw(ValueError(message))
        fake.get_doc=self.document; fake.db=Row(get_value=self.value,exists=lambda *a:False,sql=self.sql)
        utils=types.ModuleType('frappe.utils');utils.cint=lambda v:int(v or 0);utils.flt=lambda v:float(v or 0)
        utils.today=lambda:TODAY;utils.now_datetime=lambda:datetime.datetime(2026,12,26,12)
        idem=types.ModuleType('cfg_kanban.services.idempotency')
        idem.canonical_key=lambda *args:hashlib.sha256(json.dumps(args,default=str).encode()).hexdigest()
        events=types.ModuleType('cfg_kanban.services.events');events.record=lambda kind,**kw:self.events.append((kind,kw))
        foundation=types.ModuleType('cfg_kanban.services.logistics_foundation')
        foundation.resolve_logistics_scan=lambda value:dict(identity_type='Registered Tag Identity',state='Unused',tag_role='Main')
        foundation.validate_warehouse_company=lambda warehouse,company:self.assertEqual(self.warehouses[warehouse],company)
        foundation.post_quantity_event=lambda **kw:self.fail('Identity-only adoption must not post a stock movement or reservation')
        auth=types.ModuleType('cfg_kanban.services.operator_auth')
        def authorized(token,action=None):
            if token!='TOKEN':raise PermissionError('Invalid operator/browser session')
            if action:raise PermissionError('Normal operator has no Supervisor Override')
            return self.profile,self.session
        auth.require_operator=authorized
        identity=types.ModuleType('cfg_kanban.services.physical_identity');identity.normalize_physical_code=lambda text:text
        serial=types.ModuleType('cfg_kanban.services.serial_evidence');serial.assign_serials=lambda *a:self.fail('Unexpected serial assignment')
        batch=types.ModuleType('erpnext.stock.doctype.batch.batch');self.batch_module=batch
        bundle=types.ModuleType('erpnext.stock.doctype.serial_and_batch_bundle.serial_and_batch_bundle');self.bundle=bundle
        bundle.get_available_batches=lambda args:self.physical('bundled',args)
        bundle.get_stock_ledgers_batches=lambda args:{(row.batch_no,row.warehouse):row for row in self.physical('legacy',args)}
        bundle.get_reserved_batches_for_pos=lambda args:self.reservations('POS',args)
        modules={m.__name__:m for m in (fake,utils,idem,events,foundation,auth,identity,serial,batch,bundle)}
        p=patch.dict(sys.modules,modules);p.start();self.addCleanup(p.stop)
        spec=importlib.util.spec_from_file_location('stock_adoption_test_instance',ROOT/'services/stock_adoption.py')
        self.s=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.s)
        self.install_version('15.65.1')

    def stock(self,qty,table='legacy',item=ITEM,warehouse=WAREHOUSE,batch=BATCH,date=TODAY,cancelled=0):
        self.db.execute('insert into '+table+' values (?,?,?,?,?,?)',(item,warehouse,batch,qty,date,cancelled))

    def reserve(self,qty,kind='SRE',item=ITEM,warehouse=WAREHOUSE,batch=BATCH):
        self.db.execute('insert into reservations values (?,?,?,?,?)',(kind,item,warehouse,batch,qty))

    def tagged(self,name,qty,item=ITEM,warehouse=WAREHOUSE,batch=BATCH,**values):
        row=Row(name=name,doctype='CFG Kanban Handling Unit',inventory_company='CO',current_warehouse=warehouse,
            item_code=item,batch_no=batch,current_qty=qty,tag_kind='Main Stock Tag',identity_state='Active',**values)
        self.records.setdefault(row.doctype,{})[name]=row; return row

    def physical(self,table,args):
        self.physical_calls.append((table,dict(args)))
        self.assertTrue(args['for_stock_levels'])
        data=self.db.execute('select batch as batch_no,warehouse,sum(qty) as qty from '+table+
            ' where item=? and warehouse=? and batch=? and posting_date<=? and is_cancelled=0 group by batch,warehouse',
            (args['item_code'],args['warehouse'],args['batch_no'],args['posting_date']))
        return [Row(dict(row)) for row in data]

    def reservations(self,kind,args):
        rows=self.db.execute('select batch,warehouse,sum(qty) as qty from reservations where kind=? and item=? and warehouse=? and batch=? group by batch,warehouse',
            (kind,args['item_code'],args['warehouse'],args['batch_no']))
        return {(r['batch'],r['warehouse']):Row(batch_no=r['batch'],warehouse=r['warehouse'],qty=-r['qty']) for r in rows}

    def install_version(self,version):
        def available(args,ignore_reserved=False,negative=False):
            self.batch_calls.append((version,dict(args),ignore_reserved))
            actual=sum(r.qty for table in ('legacy','bundled') for r in self.physical(table,args))
            held=sum(-r.qty for r in self.reservations('POS',args).values())
            if not ignore_reserved:held+=sum(-r.qty for r in self.reservations('SRE',args).values())
            return actual-held if negative else max(0,actual-held)
        # Exact parameter names/order verified against both tagged upstream sources.
        def older(batch_no=None,warehouse=None,item_code=None,posting_date=None,posting_time=None,
                  ignore_voucher_nos=None,for_stock_levels=False,consider_negative_batches=False,do_not_check_future_batches=False):
            return available(dict(batch_no=batch_no,warehouse=warehouse,item_code=item_code,posting_date=posting_date,for_stock_levels=for_stock_levels))
        def newer(batch_no=None,warehouse=None,item_code=None,creation=None,posting_date=None,posting_time=None,
                  ignore_voucher_nos=None,for_stock_levels=False,consider_negative_batches=False,do_not_check_future_batches=False,ignore_reserved_stock=False):
            return available(dict(batch_no=batch_no,warehouse=warehouse,item_code=item_code,posting_date=posting_date,
                for_stock_levels=for_stock_levels,do_not_check_future_batches=do_not_check_future_batches,consider_negative_batches=consider_negative_batches),ignore_reserved_stock,consider_negative_batches)
        self.batch_module.get_batch_qty=older if version=='15.65.1' else newer

    def value(self,doctype,name,fields=None,as_dict=False,**kw):
        if doctype=='Warehouse':return self.warehouses.get(name)
        if doctype=='Item':return self.items.get(name)
        if doctype=='Batch':return self.batch_items.get(name) if fields=='item' else None
        if doctype=='Bin':return self.bins.get((name['item_code'],name['warehouse']))
        if doctype=='CFG Kanban Stock Adoption':
            return next((r.name for r in self.records.get(doctype,{}).values() if all(r.get(k)==v for k,v in name.items())),None)
        raise AssertionError((doctype,name,fields))

    def sql(self,query,args=None,as_dict=False,**kw):
        self.assertTrue(query.strip().lower().startswith('select '),'Adoption may not modify ERP stock tables')
        if 'from `tabBin`' in query:
            self.locks.append(args);return [('BIN',)]
        if 'from `tabCFG Kanban Handling Unit`' in query:
            company,warehouse,item,batch=args
            rows=[r for r in self.records.get('CFG Kanban Handling Unit',{}).values() if r.inventory_company==company
                and r.current_warehouse==warehouse and r.item_code==item and (r.batch_no or '')==batch
                and r.tag_kind!='Reusable Container' and r.identity_state=='Active']
            return [Row(name=r.name,current_qty=r.current_qty) for r in rows]
        raise AssertionError(query)

    def document(self,doctype,name=None):
        if isinstance(doctype,str):return self.records[doctype][name]
        row=Row(doctype);row.flags=Row()
        self.assertIn(row.doctype,('CFG Kanban Handling Unit','CFG Kanban Stock Adoption'))
        def insert(**kw):
            row.name=row.doctype+'-'+str(len(self.records.get(row.doctype,{}))+1)
            if row.doctype=='CFG Kanban Handling Unit':
                row.update(current_qty=row.qty,identity_state='Active')
            self.records.setdefault(row.doctype,{})[row.name]=row
            return row
        def db_set(values,**kw):row.update(values)
        object.__setattr__(row,'insert',insert);object.__setattr__(row,'db_set',db_set)
        return row

    def preview(self,batch=BATCH,item=ITEM,warehouse=WAREHOUSE):
        return self.s.get_existing_stock_adoption_context(warehouse,item,batch,'TOKEN')

    def adopt(self,qty=10,batch=BATCH,item=ITEM,warehouse=WAREHOUSE,token='EVENT'):
        return self.s.adopt_existing_stock(warehouse,item,qty,'NEW-MAIN','Verified existing ERP stock',
            batch_no=batch,event_token=token,operator_session_token='TOKEN')

    def test_preview_45_minus_35_is_10_with_sre_on_both_versions(self):
        for version in ('15.65.1','15.93.1'):
            with self.subTest(version=version):
                self.install_version(version);view=self.preview()
                self.assertEqual((view['erp_qty'],view['active_tagged_qty'],view['untagged_qty']),(45,35,10))
                self.assertFalse(self.profile.can_override);self.assertEqual(view['eligible_cycles'],[])
        self.assertEqual(self.f.session.user,'stock-terminal')

    def test_confirmation_on_both_versions_tags_45_without_creating_erp_stock(self):
        for version in ('15.65.1','15.93.1'):
            with self.subTest(version=version):
                h=StockAdoptionTests();h.setUp()
                try:
                    h.install_version(version);h.preview();result=h.adopt()
                    self.assertEqual(result['status'],'Adopted');view=h.preview()
                    self.assertEqual((view['erp_qty'],view['active_tagged_qty'],view['untagged_qty']),(45,45,0))
                    self.assertEqual(sum(r['qty'] for r in h.db.execute('select qty from reservations')),5)
                    self.assertNotIn('Stock Entry',h.records);self.assertEqual(len(h.events),1)
                    self.assertEqual(result['erp_qty_at_adoption'],45);self.assertEqual(result['tagged_qty_before'],35)
                    self.assertEqual(h.locks,[(ITEM,WAREHOUSE)])
                finally:h.doCleanups()

    def test_old_supported_availability_call_is_not_the_actual_balance(self):
        args=dict(batch_no=BATCH,warehouse=WAREHOUSE,item_code=ITEM,posting_date=TODAY,for_stock_levels=True)
        self.assertEqual(self.batch_module.get_batch_qty(**args),40)
        self.batch_calls.clear();self.assertEqual(self.s._erp_balance(ITEM,WAREHOUSE,BATCH),45)
        self.assertEqual(self.batch_calls,[])
        for _,scope in self.physical_calls:self.assertTrue(scope['for_stock_levels'])

    def test_old_signature_never_receives_new_keyword(self):
        self.assertNotIn('ignore_reserved_stock',inspect.signature(self.batch_module.get_batch_qty).parameters)
        self.preview();self.adopt();self.assertEqual(self.batch_calls,[])

    def test_new_signature_receives_ignore_reserved_and_retains_exact_scope(self):
        self.install_version('15.93.1');self.preview();self.adopt()
        self.assertEqual(len(self.batch_calls),2)
        for version,args,ignore in self.batch_calls:
            self.assertEqual(version,'15.93.1');self.assertTrue(ignore)
            self.assertEqual((args['batch_no'],args['warehouse'],args['item_code'],args['posting_date']),(BATCH,WAREHOUSE,ITEM,TODAY))
            self.assertTrue(args['for_stock_levels']);self.assertTrue(args['do_not_check_future_batches']);self.assertTrue(args['consider_negative_batches'])

    def test_pos_commitments_also_do_not_reduce_actual_tagging_balance(self):
        for version in ('15.65.1','15.93.1'):
            self.install_version(version);self.reserve(50,'POS')
            self.assertEqual(self.preview()['untagged_qty'],10)

    def test_second_batch_warehouse_cancelled_and_future_stock_stay_outside_scope(self):
        view=self.preview();self.assertEqual(view['erp_qty'],45)
        self.assertEqual(self.preview(batch='OTHER-BATCH')['erp_qty'],120)
        self.assertEqual(self.preview(warehouse='OTHER-WAREHOUSE')['erp_qty'],70)
        self.assertNotEqual(view['erp_qty'],self.bins[(ITEM,WAREHOUSE)])

    def test_mixed_bundle_legacy_inputs_use_both_native_readers_once(self):
        self.preview();self.assertEqual([t for t,_ in self.physical_calls],['bundled','legacy'])
        self.assertTrue(all(scope['batch_no']==BATCH and scope['warehouse']==WAREHOUSE and scope['item_code']==ITEM for _,scope in self.physical_calls))

    def test_zero_or_fully_reserved_batches_still_report_actual_quantity(self):
        self.reserve(100);self.assertEqual(self.preview()['erp_qty'],45)
        for table in ('legacy','bundled'):self.db.execute('delete from '+table+' where item=? and warehouse=? and batch=?',(ITEM,WAREHOUSE,BATCH))
        self.assertEqual(self.preview()['erp_qty'],0)
        with self.assertRaisesRegex(ValueError,'Only 0'):self.adopt(1)

    def test_above_current_untagged_balance_rejects_before_any_insert(self):
        for version in ('15.65.1','15.93.1'):
            self.install_version(version)
            with self.assertRaisesRegex(ValueError,'Only 10'):self.adopt(11)
        self.assertNotIn('CFG Kanban Stock Adoption',self.records);self.assertEqual(self.events,[])

    def test_confirmation_rechecks_changed_erp_balance_and_tagged_quantity(self):
        self.preview();self.stock(-5,'legacy')
        with self.assertRaisesRegex(ValueError,'Only 5'):self.adopt(10)
        self.stock(5,'legacy');self.tagged('ANOTHER',5)
        with self.assertRaisesRegex(ValueError,'Only 5'):self.adopt(10)
        self.assertNotIn('CFG Kanban Stock Adoption',self.records)

    def test_unbatched_stock_uses_bin_actual_and_never_calls_batch_api(self):
        self.tagged('UNBATCHED-TAG',35,item='UNBATCHED',batch=None)
        self.assertEqual(self.preview(batch=None,item='UNBATCHED')['untagged_qty'],10)
        self.adopt(10,batch=None,item='UNBATCHED');self.assertEqual(self.preview(batch=None,item='UNBATCHED')['active_tagged_qty'],45)
        self.assertEqual(self.bins[('UNBATCHED',WAREHOUSE)],45);self.assertEqual(self.physical_calls,[]);self.assertEqual(self.batch_calls,[])

    def test_duplicate_confirmation_does_not_create_a_second_tag_or_audit(self):
        first=self.adopt();second=self.adopt()
        self.assertEqual(first['name'],second['name']);self.assertEqual(len(self.events),1)
        self.assertEqual(self.preview()['active_tagged_qty'],45)

    def test_missing_or_wrong_batch_and_unauthorized_actor_still_fail(self):
        self.assertTrue(self.preview(batch=None)['batch_required'])
        with self.assertRaisesRegex(ValueError,'Batch is required'):self.adopt(batch=None)
        with self.assertRaisesRegex(ValueError,'does not belong'):self.adopt(batch='WRONG-ITEM-BATCH')
        self.profile.responsibilities=[]
        with self.assertRaises(ValueError):self.preview()
        with self.assertRaises(ValueError):self.adopt()
        self.assertEqual(self.physical_calls,[]);self.assertNotIn('CFG Kanban Stock Adoption',self.records)

    def test_wrapped_newer_function_uses_its_real_signature(self):
        self.install_version('15.93.1');original=self.batch_module.get_batch_qty
        @functools.wraps(original)
        def wrapped(*args,**kw):return original(*args,**kw)
        self.batch_module.get_batch_qty=wrapped
        self.assertEqual(self.preview()['erp_qty'],45);self.assertTrue(self.batch_calls[-1][2])

    def test_internal_typeerror_is_not_swallowed_or_retried_as_an_old_signature(self):
        def broken(batch_no=None,warehouse=None,item_code=None,posting_date=None,for_stock_levels=False,ignore_reserved_stock=False):
            raise TypeError('Unrelated ERP query failure')
        self.batch_module.get_batch_qty=broken
        with self.assertRaisesRegex(TypeError,'Unrelated ERP query failure'):self.preview()
        self.assertEqual(self.physical_calls,[])

    def test_negative_actual_discrepancy_is_visible_and_never_adoptable(self):
        self.stock(-50,'legacy')
        for version in ('15.65.1','15.93.1'):
            self.install_version(version);view=self.preview()
            self.assertEqual(view['erp_qty'],-5);self.assertEqual(view['untagged_qty'],0)
            self.assertEqual(view['tagged_excess_qty'],40)
            with self.assertRaisesRegex(ValueError,'Only 0'):self.adopt(1)

    def test_tagged_reserved_stock_is_not_subtracted_twice(self):
        self.records['CFG Kanban Handling Unit']['OLD'].update(reserved_qty=20,available_qty=15)
        self.assertEqual(self.preview()['untagged_qty'],10)


if __name__ == '__main__':unittest.main()
