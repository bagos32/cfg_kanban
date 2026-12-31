"""Isolated transaction/permission fixtures; native Bench acceptance is separate."""
import ast
import copy
import datetime as dt
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]


class Doc:
    def __init__(self,env=None,**values):
        self._env=env;self.flags=types.SimpleNamespace();self.__dict__.update(values)
    def __getattr__(self,key): return None
    def get(self,key,default=None): return self.__dict__.get(key,default)
    def update(self,values): self.__dict__.update(values);return self
    def is_new(self): return not self.get('name') or self.name not in self._env.data.get(self.doctype,{})
    def get_doc_before_save(self):
        value=self._env.data.get(self.doctype,{}).get(self.name)
        return self._env.doc(copy.deepcopy(value)) if value else None
    def as_dict(self):
        return {k:([r.as_dict() for r in v] if isinstance(v,list) else v)
            for k,v in vars(self).items() if not k.startswith('_') and k!='flags'}
    def set(self,key,value): setattr(self,key,value)
    def append(self,key,value):
        row=self._env.doc(dict(value,doctype=self._env.child_type(self.doctype,key)))
        if self.get(key) is None:setattr(self,key,[])
        getattr(self,key).append(row);return row
    def check_permission(self,kind):
        if not self._env.has_permission(self.doctype,kind,self):raise PermissionError(self.doctype+' '+kind)
    @property
    def meta(self): return Doc(has_field=lambda k:True,get_field=lambda k:Doc(options='Taxes'))
    def set_missing_values(self):
        for row in self.items or []:
            if not row.stock_uom:row.stock_uom=self._env.data['Item'][row.item_code]['stock_uom']
            if not row.conversion_factor:row.conversion_factor=1
            if not row.uom:row.uom=row.stock_uom
            if not row.warehouse:row.warehouse=self.set_warehouse
            row.stock_qty=row.qty*row.conversion_factor
        if self.taxes is None:self.taxes=[]
    def calculate_taxes_and_totals(self): pass
    def insert(self,ignore_permissions=False):
        self._env.inserts.append((self.doctype,ignore_permissions,self._env.frappe.session.user))
        if not ignore_permissions:self.check_permission('create')
        if not self.name:self.name=self._env.next(self.doctype)
        self._env.validate(self)
        if self.doctype=='CFG Kanban B2B Order':
            for previous in self._env.data.get(self.doctype,{}).values():
                if previous['source_key']==self.source_key:raise ValueError('unique source request')
            keys={r.get('claim_key') for r in self._env.data.get('CFG Kanban B2B Order Line',{}).values()}
            if any(r.claim_key in keys for r in self.items):raise ValueError('unique source line')
        self._env.persist(self);return self
    def save(self,ignore_permissions=False):
        if not ignore_permissions:self.check_permission('write')
        self._env.validate(self);self._env.persist(self);return self
    def submit(self):
        self.check_permission('submit')
        if self.doctype=='Sales Order' and self._env.fail_submit:raise ValueError('Native submit rejected')
        self.docstatus=1;self._env.persist(self);return self
    def db_set(self,key,value=None,**kwargs):
        self.update(key if isinstance(key,dict) else {key:value});self._env.persist(self)
    def reload(self):
        current=self._env.get_doc(self.doctype,self.name)
        self.__dict__.update(current.__dict__);return self
    def add_comment(self,*args): self._env.comments.append((self.doctype,self.name,args))


class Env:
    def __init__(self):
        self.data={};self.counter=0;self.inserts=[];self.locks=[];self.jobs=[];self.callbacks=[]
        self.comments=[];self.errors=[];self.points={};self.fail_submit=False;self.denied=set();self.queue_down=False
        self.allowed={'BOT':{'A','B'},'SELLER':{'A'},'MFG':{'B'},'Administrator':{'A','B'}}
        f=types.ModuleType('frappe');self.frappe=f
        f.session=Doc(user='SELLER');f.PermissionError=PermissionError;f.ValidationError=ValueError;f.UniqueValidationError=ValueError
        f.whitelist=lambda *a,**k:lambda fn:fn
        f.throw=lambda message,*a,**k:(_ for _ in ()).throw((a[0] if a and isinstance(a[0],type) else ValueError)(message))
        f.get_doc=self.get_doc;f.new_doc=lambda kind:self.doc(dict(doctype=kind,items=[],taxes=[],docstatus=0))
        f.get_cached_doc=self.get_doc;f.get_all=self.get_all;f.has_permission=self.has_permission
        f.get_meta=lambda *a,**k:Doc(has_field=lambda key:True,get_field=lambda key:Doc(options="Taxes"))
        f.get_roles=lambda user=None:['Manufacturing Manager'] if (user or f.session.user)=='MFG' else ['System Manager'] if (user or f.session.user)=='Administrator' else ['Sales User']
        f.only_for=lambda roles:None if f.session.user in ('Administrator','MFG') else f.throw('Role denied',PermissionError)
        f.parse_json=lambda value:json.loads(value) if isinstance(value,str) else value
        f.as_json=json.dumps;f.set_user=lambda user:setattr(f.session,'user',user)
        f.log_error=lambda **k:self.errors.append(k);f.get_traceback=lambda:'fixture error'
        f.enqueue=self.enqueue
        f.permissions=Doc(get_user_permissions=lambda user:{'Company':list(self.allowed.get(user,set()))},
            get_allowed_docs_for_doctype=lambda values,target:values)
        f.db=Doc(get_value=self.get_value,exists=self.exists,sql=self.sql,set_value=self.set_value,
            savepoint=lambda point:self.points.update({point:copy.deepcopy(self.data)}),
            rollback=lambda save_point:self._rollback(save_point),escape=lambda v:"'"+v.replace("'","''")+"'",
            after_commit=Doc(add=self.callbacks.append),has_column=lambda *a:True)
        utils=types.ModuleType('frappe.utils')
        utils.cint=lambda x:int(x or 0);utils.flt=lambda x:float(x or 0)
        utils.now_datetime=lambda:dt.datetime(2026,12,31,12)
        utils.today=lambda:'2026-12-31';utils.get_datetime=lambda x:dt.datetime.fromisoformat(str(x)) if isinstance(x,str) else x
        utils.getdate=lambda x:dt.date.fromisoformat(str(x)[:10])
        utils.add_to_date=lambda x,minutes=0,**k:x+dt.timedelta(minutes=minutes)
        utils.add_days=lambda x,n:x
        idem=types.ModuleType('cfg_kanban.services.idempotency')
        idem.canonical_key=lambda ns,*parts:hashlib.sha256(json.dumps([ns,*parts],sort_keys=True,default=str).encode()).hexdigest()
        def insert_once(doc,key,ignore_permissions=False):
            existing=self.get_value(doc.doctype,{'idempotency_key':key},'name')
            if existing:return self.get_doc(doc.doctype,existing),False
            doc.idempotency_key=key;return doc.insert(ignore_permissions),True
        idem.insert_once=insert_once
        gateway=types.ModuleType('cfg_kanban.integrations.erp_gateway');gateway.HANDLERS={};gateway.execute_command=lambda *a:None
        triggers=types.ModuleType('cfg_kanban.services.triggers');triggers.create_work_order_command=lambda signal:None
        events=types.ModuleType('cfg_kanban.services.events');events.record=lambda *a,**k:None
        native_po=types.ModuleType('erpnext.buying.doctype.purchase_order.purchase_order')
        native_po.make_inter_company_sales_order=self.map_order
        native_si=types.ModuleType('erpnext.accounts.doctype.sales_invoice.sales_invoice')
        native_si.validate_inter_company_party=lambda *a:None
        trace=types.ModuleType('cfg_kanban.services.trace_policy');trace.effective_trace_policy=lambda *a:{'production_output_tag_policy':'Required Physical Tag'}
        self.patcher=patch.dict(sys.modules,{'frappe':f,'frappe.utils':utils,idem.__name__:idem,gateway.__name__:gateway,
            triggers.__name__:triggers,events.__name__:events,native_po.__name__:native_po,native_si.__name__:native_si,trace.__name__:trace})
        self.patcher.start();self.loaded={}
        for name in ('order_to_make_model','order_to_make_access','order_to_make','order_to_make_native','exact_sales_production','exact_sales_identity','sales_demand'):
            self.load(name)
        tree=ast.parse((ROOT/'integrations/erp_gateway.py').read_text())
        function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='execute_command')
        gateway.__dict__.update(frappe=f,json=json,now_datetime=utils.now_datetime)
        exec(compile(ast.Module(body=[function],type_ignores=[]),'erp_gateway.py','exec'),gateway.__dict__)
        gateway.HANDLERS.update({'Create B2B Purchase Order':self.native.purchase_order,'Create B2B Sales Order':self.native.sales_order})
        self.seed()
    @property
    def model(self):return self.loaded['order_to_make_model']
    @property
    def service(self):return self.loaded['order_to_make']
    @property
    def access(self):return self.loaded['order_to_make_access']
    @property
    def native(self):return self.loaded['order_to_make_native']
    @property
    def exact(self):return self.loaded['exact_sales_production']
    @property
    def identity(self):return self.loaded['exact_sales_identity']
    def close(self):self.patcher.stop()
    def load(self,name):
        full='cfg_kanban.services.'+name
        module=types.ModuleType(full);module.__file__=str(ROOT/'services'/f'{name}.py')
        sys.modules[full]=module;None
        # patch.dict restores the whole module dictionary on teardown.
        exec(compile(Path(module.__file__).read_text(),module.__file__,'exec'),module.__dict__)
        self.loaded[name]=module
    def next(self,kind):self.counter+=1;return kind.replace(' ','_')+'-'+str(self.counter)
    def child_type(self,parent,key):
        if key=='taxes':return 'Taxes'
        return {'CFG Kanban B2B Order':'CFG Kanban B2B Order Line','Purchase Order':'Purchase Order Item',
            'Sales Order':'Sales Order Item','CFG Kanban Intercompany Order Policy':'CFG Kanban Intercompany Order Item'}.get(parent,'Row')
    def doc(self,values):
        values=copy.deepcopy(values);kind=values.get('doctype','Row')
        for key,value in list(values.items()):
            if isinstance(value,list):values[key]=[self.doc(dict(r,doctype=r.get('doctype',self.child_type(kind,key)))) if isinstance(r,dict) else r for r in value]
        values.setdefault('docstatus',0)
        return Doc(self,**values)
    def add(self,kind,name,**values):
        doc=self.doc(dict(doctype=kind,name=name,**values));self.persist(doc);return self.get_doc(kind,name)
    def persist(self,doc):
        for key in ('items','taxes','companies'):
            for row in doc.get(key) or []:
                if not row.name:row.name=self.next(row.doctype)
                row.parent=doc.name;self.data.setdefault(row.doctype,{})[row.name]=row.as_dict()
        self.data.setdefault(doc.doctype,{})[doc.name]=doc.as_dict()
    def validate(self,doc):
        if doc.doctype=='CFG Kanban B2B Order':self.service.validate_request(doc)
        if doc.doctype=='CFG Kanban Demand':
            self.exact.protect_demand(doc)
            company=self.access.demand_company(doc)
            if not company:raise ValueError('Demand Company mismatch')
            doc.company=company
    @staticmethod
    def matches(row,filters):
        for key,value in (filters or {}).items():
            actual=row.get(key)
            if isinstance(value,(list,tuple)):
                op,expected=value
                if op=='in' and actual not in expected:return False
                if op=='<' and not (actual<expected):return False
                if op=='!=' and actual==expected:return False
            elif actual!=value:return False
        return True
    def get_doc(self,kind,name=None):
        if isinstance(kind,dict):return self.doc(kind)
        if name not in self.data.get(kind,{}):raise ValueError('Missing '+kind+' '+str(name))
        return self.doc(self.data[kind][name])
    def get_value(self,kind,filters,field='name',as_dict=False):
        rows=[r for r in self.data.get(kind,{}).values() if self.matches(r,filters)] if isinstance(filters,dict) else [self.data.get(kind,{}).get(filters)]
        rows=[r for r in rows if r]
        if not rows:return None
        row=rows[0]
        if isinstance(field,(list,tuple)):
            return self.doc({k:row.get(k) for k in field}) if as_dict else tuple(row.get(k) for k in field)
        return row.get(field)
    def exists(self,kind,filters=None):
        if kind=='DocType':return True
        return self.get_value(kind,filters)
    def get_all(self,kind,filters=None,fields=None,pluck=None,or_filters=None,limit_page_length=0,**kwargs):
        rows=[r for r in self.data.get(kind,{}).values() if self.matches(r,filters)]
        if or_filters:rows=[r for r in rows if any(r.get(k)==v for k,v in or_filters.items())]
        if limit_page_length:rows=rows[:limit_page_length]
        return [r.get(pluck) for r in rows] if pluck else [self.doc({k:r.get(k) for k in fields}) for r in rows]
    def set_value(self,kind,name,key,value=None,**kwargs):
        self.data[kind][name].update(key if isinstance(key,dict) else {key:value})
    def sql(self,query,args=None,**kwargs):
        if 'for update' in query:self.locks.append((query,args));return []
        if 'sum(sed.transfer_qty)' in query:
            wo,order,line,item,excluded=args
            related=lambda se:se.get('work_order')==wo or (self.data.get('Work Order',{}).get(se.get('work_order'),{}).get('cfg_sales_order')==order and self.data.get('Work Order',{}).get(se.get('work_order'),{}).get('cfg_sales_order_item_row')==line)
            return [(sum(r.get('transfer_qty',0) for se in self.data.get('Stock Entry',{}).values()
                if se.get('docstatus')==1 and se.get('purpose')=='Manufacture' and related(se) and se['name']!=excluded
                for r in se.get('items',[]) if r.get('item_code')==item and r.get('t_warehouse')),)]
        raise AssertionError(query)
    def _rollback(self,point):self.data=copy.deepcopy(self.points[point])
    def has_permission(self,kind,action='read',doc=None,user=None,ptype=None,**kwargs):
        action=ptype or action;user=user or self.frappe.session.user
        if (user,kind,action) in self.denied:return False
        if user=='BOT' and action=='create' and kind in ('Stock Entry','Work Order','Sales Invoice','Purchase Invoice','Delivery Note','Purchase Receipt'):return False
        if kind=='Company' and doc and doc.name not in self.allowed.get(user,set()):return False
        return not doc or not doc.get('company') or doc.company in self.allowed.get(user,set())
    def enqueue(self,*args,**kwargs):
        if self.queue_down:raise RuntimeError('queue down')
        self.jobs.append((args,kwargs))
    def map_order(self,name):
        po=self.get_doc('Purchase Order',name)
        doc=self.frappe.new_doc('Sales Order');doc.update(dict(company='B',customer='IC',currency='MYR',selling_price_list='INTERNAL'))
        for row in po.items:
            doc.append('items',dict(item_code=row.item_code,qty=row.qty,uom=row.uom,stock_uom=row.stock_uom,
                conversion_factor=1,rate=row.rate,purchase_order=po.name,purchase_order_item=row.name))
        return doc
    def seed(self):
        for company in ('A','B'):self.add('Company',company,default_currency='MYR')
        self.add('Warehouse','AW',company='A',is_group=0,disabled=0);self.add('Warehouse','BW',company='B',is_group=0,disabled=0)
        self.add('User','BOT',enabled=1)
        self.add('Supplier','SUP',disabled=0,is_internal_supplier=1,represents_company='B',companies=[dict(company='A')])
        self.add('Customer','IC',disabled=0,is_internal_customer=1,represents_company='A',companies=[dict(company='B')])
        self.add('Customer','EXT',cfg_default_fulfilment_mode='Order to Make',cfg_b2b_policy='P')
        self.add('Price List','INTERNAL',enabled=1,buying=1,selling=1,currency='MYR')
        self.add('Item','PRODUCT',disabled=0,is_stock_item=1,has_batch_no=0,has_serial_no=0,stock_uom='Nos')
        self.add('Item Price','PRICE',price_list='INTERNAL',item_code='PRODUCT',uom='Nos',price_list_rate=3,
            supplier=None,customer=None,valid_from='2026-01-01',valid_upto=None)
        self.add('Account','A-TAX',company='A');self.add('Account','B-TAX',company='B')
        self.add('Purchase Taxes and Charges Template','BUY-TAX',company='A',taxes=[dict(charge_type='On Net Total',account_head='A-TAX',rate=0)])
        self.add('Sales Taxes and Charges Template','SELL-TAX',company='B',taxes=[dict(charge_type='On Net Total',account_head='B-TAX',rate=0)])
        self.add('BOM','BOM',company='B',item='PRODUCT',docstatus=1,is_active=1,with_operations=1)
        self.add('CFG Kanban Master','MASTER',active=1,control_type='Production',company='B',item_code='PRODUCT',stock_uom='Nos',
            destination_warehouse='BW',production_policy=self.model.EXACT,enable_sales_order_trigger=1,
            demand_scope='Customer',demand_scope_value='IC',bom='BOM')
        self.add(self.model.POLICY,'P',policy_name='P',revision=1,enabled=1,finance_approved=1,finance_approval_reference='DEV-APPROVED',
            source_company='A',manufacturing_company='B',internal_supplier='SUP',internal_customer='IC',execution_user='BOT',
            price_list='INTERNAL',currency='MYR',buying_taxes='BUY-TAX',selling_taxes='SELL-TAX',receiving_warehouse='AW',manufacturing_warehouse='BW',
            items=[dict(item_code='PRODUCT',manufacturing_item='PRODUCT',stock_uom='Nos',production_master='MASTER')])
        self.add('Sales Order','SOURCE',company='A',customer='EXT',docstatus=1,status='To Deliver and Bill',
            cfg_fulfilment_mode=self.model.MODE,cfg_b2b_policy='P',items=[dict(name='SOURCE-LINE',item_code='PRODUCT',qty=100,
            delivered_qty=0,uom='Nos',stock_uom='Nos',conversion_factor=1,stock_qty=100,warehouse='AW',delivery_date='2027-01-05',cfg_fulfilment_mode=self.model.MODE)])
    def request(self):
        self.service.on_submit(self.get_doc('Sales Order','SOURCE'))
        return next(iter(self.data[self.model.REQUEST]))
    def execute(self):
        name=self.request();self.service.execute(name);return self.get_doc(self.model.REQUEST,name)


class OrderToMakeTests(unittest.TestCase):
    def setUp(self):self.e=Env()
    def tearDown(self):self.e.close()
    def test_disabled_route_is_durable_and_posts_nothing(self):
        self.e.data[self.e.model.POLICY]['P']['enabled']=0
        name=self.e.request();self.assertEqual(self.e.get_doc(self.e.model.REQUEST,name).status,'Pending Setup')
        self.assertNotIn('Purchase Order',self.e.data);self.assertFalse(self.e.callbacks)
    def test_full_chain_has_exact_rows_and_native_permission_checks(self):
        r=self.e.execute();self.assertEqual(r.status,'Demand Waiting Approval',r.last_error)
        self.assertEqual(len(r.items),1)
        so=self.e.get_doc('Sales Order',r.sales_order);po=self.e.get_doc('Purchase Order',r.purchase_order)
        self.assertEqual((so.company,so.customer,so.items[0].qty,so.items[0].warehouse),('B','IC',100,'BW'))
        self.assertEqual((po.company,po.supplier,po.items[0].warehouse),('A','SUP','AW'))
        self.assertEqual((so.inter_company_order_reference,po.inter_company_order_reference),(po.name,so.name))
        self.assertEqual(so.items[0].purchase_order_item,po.items[0].name)
        self.assertEqual(so.items[0].rate,3)
        self.assertEqual(so.cfg_fulfilment_mode,'Order to Make')
        self.assertEqual(len(self.e.data['CFG Kanban Demand']),1)
        d=self.e.get_doc('CFG Kanban Demand',r.items[0].sales_demand)
        self.assertEqual((d.production_policy,d.recommended_qty,d.maximum_authorized_qty),(self.e.model.EXACT,100,100))
        self.assertNotIn('Batch',self.e.data);self.assertNotIn('Work Order',self.e.data);self.assertNotIn('Stock Entry',self.e.data)
        self.assertTrue(all(not ignored and actor=='BOT' for kind,ignored,actor in self.e.inserts if kind in ('Sales Order','Purchase Order')))
        self.assertEqual(self.e.frappe.session.user,'SELLER')
    def test_retry_returns_same_chain_and_demand(self):
        r=self.e.execute();self.assertEqual(r.status,'Demand Waiting Approval',r.last_error)
        self.e.service.execute(r.name)
        self.assertEqual(len(self.e.data['Purchase Order']),1)
        self.assertEqual(len(self.e.data['Sales Order']),2)
        self.assertEqual(len(self.e.data['CFG Kanban Demand']),1)
        self.assertTrue(any('B2B Order`' in q for q,_ in self.e.locks))
    def test_failed_native_submit_rolls_back_all_targets_but_preserves_request(self):
        self.e.fail_submit=True;r=self.e.execute()
        self.assertEqual(r.status,'Failed');self.assertIn('Native submit rejected',r.last_error)
        self.assertFalse(self.e.data.get('Purchase Order'));self.assertEqual(len(self.e.data['Sales Order']),1)
        self.e.fail_submit=False;self.e.service.execute(r.name)
        self.assertEqual(self.e.get_doc(self.e.model.REQUEST,r.name).status,'Demand Waiting Approval')
    def test_stock_lines_never_enter_target(self):
        so=self.e.get_doc('Sales Order','SOURCE');so.append('items',dict(item_code='PRODUCT',qty=25,uom='Nos',stock_uom='Nos',conversion_factor=1,stock_qty=25,cfg_fulfilment_mode='Stock'))
        self.e.persist(so);r=self.e.execute();self.assertEqual(len(r.items),1)
        self.assertEqual(len(self.e.get_doc('Sales Order',r.sales_order).items),1)
    def test_two_source_lines_same_item_remain_separate(self):
        so=self.e.get_doc('Sales Order','SOURCE');row=so.items[0].as_dict();row['name']='SECOND';row['qty']=40;row['stock_qty']=40
        so.append('items',row);self.e.persist(so);r=self.e.execute()
        self.assertEqual(r.status,'Demand Waiting Approval',r.last_error)
        self.assertEqual(len(r.items),2);self.assertEqual(len(self.e.data['CFG Kanban Demand']),2)
        self.assertEqual(len({x.claim_key for x in r.items}),2)
    def test_queue_failure_preserves_pending_request(self):
        self.e.queue_down=True;name=self.e.request()
        for callback in self.e.callbacks:callback()
        self.assertEqual(self.e.get_doc(self.e.model.REQUEST,name).status,'Pending')
        self.assertTrue(self.e.errors)
    def test_wrong_company_and_forged_origin_rejected(self):
        so=self.e.get_doc('Sales Order','SOURCE');so.company='B'
        with self.assertRaises(PermissionError):self.e.service.validate_sales_order(so)
        new=self.e.frappe.new_doc('Sales Order');new.cfg_b2b_origin='Manufacturer Target'
        with self.assertRaises(PermissionError):self.e.service.validate_sales_order(new)
    def test_role_revocation_stops_native_order_creation(self):
        self.e.denied.add(('BOT','Purchase Order','create'));r=self.e.execute()
        self.assertEqual(r.status,'Failed');self.assertFalse(self.e.data.get('Purchase Order'))
    def test_overpowered_executor_is_rejected(self):
        saved=self.e.has_permission
        self.e.frappe.has_permission=lambda kind,action='read',**kw:True if kind=='Stock Entry' and action=='create' else saved(kind,action,**kw)
        r=self.e.execute();self.assertEqual(r.status,'Failed');self.assertFalse(self.e.data.get('Purchase Order'))
    def test_finance_requires_both_templates_and_explicit_company_scope(self):
        self.e.data[self.e.model.POLICY]['P']['buying_taxes']=None
        r=self.e.execute();self.assertIn('buying_taxes',r.last_error);self.assertFalse(self.e.data.get('Purchase Order'))
        self.e.data[self.e.model.POLICY]['P']['buying_taxes']='BUY-TAX'
        self.e.allowed['BOT']={'B'}
        with self.assertRaises(PermissionError):self.e.service.configuration(self.e.get_doc(self.e.model.POLICY,'P'))
    def test_source_change_blocks_retry(self):
        name=self.e.request();self.e.data['Sales Order']['SOURCE']['items'][0]['qty']=90
        self.e.data['Sales Order']['SOURCE']['items'][0]['stock_qty']=90
        self.e.service.execute(name)
        self.assertEqual(self.e.get_doc(self.e.model.REQUEST,name).status,'Needs Reconciliation')
    def test_native_target_feedback_does_not_create_second_chain(self):
        r=self.e.execute();target=self.e.get_doc('Sales Order',r.sales_order)
        self.e.service.on_submit(target)
        target.items[0].delivered_qty=10
        self.e.service.on_change(target)
        self.assertEqual(self.e.get_doc(self.e.model.REQUEST,r.name).status,'Demand Waiting Approval')
    def test_target_contract_drift_requires_reconciliation(self):
        r=self.e.execute();target=self.e.get_doc('Sales Order',r.sales_order)
        target.items[0].qty=90;self.e.service.on_change(target)
        self.assertEqual(self.e.get_doc(self.e.model.REQUEST,r.name).status,'Needs Reconciliation')
    def test_cancel_before_target_keeps_claim_history(self):
        name=self.e.request();so=self.e.get_doc('Sales Order','SOURCE');so.docstatus=2
        self.e.service.on_change(so)
        self.assertEqual(self.e.get_doc(self.e.model.REQUEST,name).status,'Cancelled')
        self.assertEqual(len(self.e.data['CFG Kanban B2B Order Line']),1)
    def test_tag_claim_cannot_be_cleared(self):
        self.e.add('CFG Kanban Handling Unit','TAG',exact_sales_claim='CLAIM')
        tag=self.e.get_doc('CFG Kanban Handling Unit','TAG');tag.exact_sales_claim=None
        with self.assertRaises(ValueError):self.e.identity.validate_tag(tag)
    def test_cross_order_merge_rejected_and_empty_split_inherits(self):
        self.e.add('CFG Kanban Handling Unit','S',exact_sales_claim='C1',current_qty=50)
        self.e.add('CFG Kanban Handling Unit','T',exact_sales_claim='C2',current_qty=10)
        with self.assertRaises(ValueError):self.e.identity.propagate('S','T',{'destination_qty_delta':5},'X','X')
        self.e.add('CFG Kanban Handling Unit','EMPTY',exact_sales_claim=None,current_qty=0)
        self.e.identity.propagate('S','EMPTY',{'destination_qty_delta':5},'X','X')
        self.assertEqual(self.e.data['CFG Kanban Handling Unit']['EMPTY']['exact_sales_claim'],'C1')
    def test_zero_and_nonfinite_quantities_fail_and_uom_is_normalized(self):
        with self.assertRaises(ValueError):self.e.model.stock_quantity({'qty':1,'conversion_factor':0})
        with self.assertRaises(ValueError):self.e.model.number(float('nan'))
        self.assertEqual(self.e.model.stock_quantity({'qty':10,'delivered_qty':2,'conversion_factor':5},outstanding=True),40)
        self.assertEqual(self.e.model.canonical_number(100),self.e.model.canonical_number(100.0))
    def test_company_permissions_apply_to_query_and_direct_demand(self):
        r=self.e.execute();d=self.e.get_doc('CFG Kanban Demand',r.items[0].sales_demand)
        self.assertFalse(self.e.access.demand_permission(d,'SELLER'))
        self.assertIn("'A'",self.e.access.demand_query('SELLER'))
        self.assertNotIn("'B'",self.e.access.demand_query('SELLER'))
    def test_existing_stock_cannot_change_exact_demand(self):
        self.e.add('Bin','LOTS',item_code='PRODUCT',warehouse='BW',actual_qty=10000,projected_qty=10000)
        r=self.e.execute();d=self.e.get_doc('CFG Kanban Demand',r.items[0].sales_demand)
        self.assertEqual(d.recommended_qty,100)
    def test_amended_source_stops_before_new_order(self):
        old=self.e.execute()
        row=self.e.get_doc('Sales Order','SOURCE');row.name='AMENDED';row.amended_from='SOURCE';row.items[0].name='NEW-LINE'
        self.e.persist(row);self.e.service.on_submit(row)
        requests=list(self.e.data[self.e.model.REQUEST].values())
        self.assertEqual(requests[-1]['status'],'Needs Reconciliation')
        self.assertEqual(len(self.e.data['Purchase Order']),1)
    def test_rejected_price_does_not_fall_back_to_retail(self):
        self.e.data['Item Price'].clear();r=self.e.execute()
        self.assertEqual(r.status,'Failed');self.assertIn('No valid approved internal Item Price',r.last_error)
        self.assertFalse(self.e.data.get('Purchase Order'))
    def test_posted_quantity_uses_stock_uom_and_excludes_cancelled_and_other_wo(self):
        self.e.add('Stock Entry','M1',docstatus=1,purpose='Manufacture',work_order='WO',items=[dict(item_code='PRODUCT',t_warehouse='BW',transfer_qty=25)])
        self.e.add('Stock Entry','M2',docstatus=2,purpose='Manufacture',work_order='WO',items=[dict(item_code='PRODUCT',t_warehouse='BW',transfer_qty=1000)])
        self.e.add('Stock Entry','M3',docstatus=1,purpose='Manufacture',work_order='OTHER',items=[dict(item_code='PRODUCT',t_warehouse='BW',transfer_qty=1000)])
        self.assertEqual(self.e.exact.posted_qty(Doc(work_order='WO',item_code='PRODUCT')),25)

    def test_manufacture_exact_cap_and_partial_posting(self):
        r=self.e.execute();d=self.e.get_doc('CFG Kanban Demand',r.items[0].sales_demand)
        d.status='Released';self.e.persist(d)
        cycle=Doc(name='CYCLE',production_policy=self.e.model.EXACT,sales_demand=d.name,
            work_order='WO',item_code='PRODUCT',destination_warehouse='BW')
        self.e.add('Stock Entry','FIRST',docstatus=1,purpose='Manufacture',work_order='WO',
            items=[dict(item_code='PRODUCT',t_warehouse='BW',transfer_qty=25)])
        entry=Doc(name='NEXT',work_order='WO',items=[Doc(item_code='PRODUCT',t_warehouse='BW',transfer_qty=75,batch_no=None)])
        self.e.exact.validate_manufacture(entry,cycle)
        entry.items.append(Doc(item_code='SCRAP',t_warehouse='SCRAP-STORE',transfer_qty=2,is_scrap_item=1))
        self.e.exact.validate_manufacture(entry,cycle)
        entry.items[0].transfer_qty=76
        with self.assertRaises(ValueError):self.e.exact.validate_manufacture(entry,cycle)
        entry.items[0].transfer_qty=75;entry.items[0].t_warehouse='AW'
        with self.assertRaises(ValueError):self.e.exact.validate_manufacture(entry,cycle)
    def test_released_demand_evaluation_never_creates_another_demand(self):
        r=self.e.execute();d=self.e.get_doc('CFG Kanban Demand',r.items[0].sales_demand)
        d.status='Released';self.e.persist(d)
        self.e.service.execute(r.name)
        self.assertEqual(len(self.e.data['CFG Kanban Demand']),1)
        self.assertEqual(self.e.get_doc(self.e.model.REQUEST,r.name).status,'Production Released')
    def test_pending_history_cannot_be_overwritten_even_by_internal_save(self):
        name=self.e.request();r=self.e.get_doc(self.e.model.REQUEST,name)
        r.items[0].qty=999
        with self.assertRaises(ValueError):self.e.service._save(r)
    def test_completed_target_drift_rejected_under_worker_lock(self):
        r=self.e.execute();self.e.data['Sales Order'][r.sales_order]['items'][0]['rate']=1
        self.e.service.execute(r.name)
        self.assertEqual(self.e.get_doc(self.e.model.REQUEST,r.name).status,'Needs Reconciliation')
        self.assertEqual(len(self.e.data['Purchase Order']),1)
    def test_private_native_handler_rejects_direct_calls(self):
        r=self.e.execute()
        with self.assertRaises(PermissionError):
            self.e.native.purchase_order(Doc(b2b_order=r.name),{'b2b_order':r.name})
    def test_permission_safe_progress_and_forged_request_id(self):
        r=self.e.execute()
        status=self.e.service.progress(r.name)
        self.assertNotIn('execution_user',status);self.assertNotIn('last_error',status)
        self.e.allowed['SELLER']=set()
        with self.assertRaises(PermissionError):self.e.service.progress(r.name)
    def test_exact_intercompany_reference_fields_and_wrong_route_rejection(self):
        r=self.e.execute();claim=r.items[0].claim_key
        self.e.add('CFG Kanban Handling Unit','TAG',exact_sales_claim=claim,current_qty=25)
        manifest=Doc(source_company='B',destination_company='A',internal_customer='IC',internal_supplier='SUP',
            source_warehouse='BW',destination_warehouse='AW',selling_price_list='INTERNAL',buying_price_list='INTERNAL')
        row=Doc(handling_unit='TAG',item_code='PRODUCT')
        refs=self.e.identity.dispatch_fields(manifest,row)
        self.assertEqual((refs['against_sales_order'],refs['purchase_order']),(r.sales_order,r.purchase_order))
        manifest.destination_company='OTHER'
        with self.assertRaises(ValueError):self.e.identity.dispatch_fields(manifest,row)
    def test_pure_stock_source_has_no_b2b_request(self):
        so=self.e.get_doc('Sales Order','SOURCE');so.items[0].cfg_fulfilment_mode='Stock'
        self.e.service.on_submit(so)
        self.assertFalse(self.e.data.get(self.e.model.REQUEST))

    def test_operation_cycle_cannot_hide_exact_work_order_owner(self):
        self.e.add('CFG Kanban Cycle','OWNER',production_policy=self.e.model.EXACT)
        self.e.add('CFG Kanban Cycle','OPERATION',production_policy='Stock Replenishment')
        self.e.add('Work Order','WO',cfg_kanban_cycle='OWNER')
        entry=Doc(purpose='Manufacture',work_order='WO',cfg_kanban_cycle='OPERATION',stock_entry_type='Custom Manufacture')
        self.assertEqual(self.e.exact.owner_cycle(entry).name,'OWNER')
    def test_numeric_overflow_is_rejected_before_a_claim(self):
        with self.assertRaises(ValueError):self.e.model.stock_quantity({'qty':'1e300','conversion_factor':'1e300'})

    def test_exact_authorized_maximum_and_release_cannot_be_changed_by_generic_save(self):
        r=self.e.execute();d=self.e.get_doc('CFG Kanban Demand',r.items[0].sales_demand)
        d.maximum_authorized_qty=999
        with self.assertRaises(PermissionError):d.save(ignore_permissions=True)
        d=self.e.get_doc('CFG Kanban Demand',r.items[0].sales_demand);d.status='Released'
        with self.assertRaises(PermissionError):d.save(ignore_permissions=True)
        with self.e.exact.trusted():d.save(ignore_permissions=True)
        self.assertEqual(self.e.get_doc('CFG Kanban Demand',d.name).status,'Released')
    def test_exact_cycle_cannot_switch_to_an_unrestricted_policy(self):
        self.e.add('CFG Kanban Cycle','C',company='B',production_policy=self.e.model.EXACT,
            sales_demand='D',sales_order='SO',planned_qty=100)
        c=self.e.get_doc('CFG Kanban Cycle','C');c.production_policy='Stock Replenishment'
        with self.assertRaises(ValueError):self.e.exact.protect_cycle(c)

    def test_replacement_work_order_does_not_reset_exact_posted_quantity(self):
        self.e.add('Work Order','OLD',cfg_sales_order='SO',cfg_sales_order_item_row='LINE')
        self.e.add('Work Order','NEW',cfg_sales_order='SO',cfg_sales_order_item_row='LINE')
        self.e.add('Stock Entry','EARLIER',docstatus=1,purpose='Manufacture',work_order='OLD',items=[dict(item_code='PRODUCT',t_warehouse='BW',transfer_qty=25)])
        cycle=Doc(work_order='NEW',item_code='PRODUCT',sales_order='SO',sales_order_item_row='LINE')
        self.assertEqual(self.e.exact.posted_qty(cycle),25)

    def test_physical_card_cannot_create_unclaimed_exact_work_order(self):
        self.e.add('CFG Kanban Cycle','UNCLAIMED',production_policy=None,sales_demand=None)
        self.e.add('CFG Kanban Signal','SIGNAL',kanban_master='MASTER',kanban_cycle='UNCLAIMED')
        tree=ast.parse((ROOT/'services/triggers.py').read_text())
        function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='create_work_order_command')
        namespace={'frappe':self.e.frappe}
        exec(compile(ast.Module(body=[function],type_ignores=[]),'triggers.py','exec'),namespace)
        with self.assertRaisesRegex(ValueError,'authorized Sales Demand release'):
            namespace['create_work_order_command']('SIGNAL')


if __name__=='__main__':unittest.main()
