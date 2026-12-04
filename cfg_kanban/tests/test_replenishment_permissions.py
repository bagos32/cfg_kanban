"""Transactional fixtures for native-authority release and partial PO failures.

No site, stock or financial document is used. The document substitute models
Frappe v15's persistent ignore_permissions flag and normal Create/Write/Submit
checks; native site/controller acceptance remains a separate checklist.
"""
import ast
import copy
import datetime as dt
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def load(path, values, names=None):
    module = types.ModuleType('cfg_kanban.' + path[:-3].replace('/', '.'))
    module.__dict__.update(values)
    nodes = []
    for node in ast.parse((ROOT / path).read_text()).body:
        if isinstance(node, (ast.FunctionDef, ast.Assign)) and (names is None or isinstance(node, ast.FunctionDef) and node.name in names):
            if isinstance(node, ast.FunctionDef): node.decorator_list = []
            nodes.append(node)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), path, 'exec'), module.__dict__)
    return module


class Doc(dict):
    def __init__(self, env, values):
        super().__init__(values)
        object.__setattr__(self, '_env', env)
        object.__setattr__(self, 'flags', types.SimpleNamespace(ignore_permissions=False))
    def __getattribute__(self, name):
        if not name.startswith('_') and dict.__contains__(self, name): return self[name]
        return super().__getattribute__(name)
    def __getattr__(self, name): return self.get(name)
    def __setattr__(self, name, value): self[name] = value
    def __deepcopy__(self, memo): return Doc(self._env, copy.deepcopy(dict(self), memo))
    def set(self, key, value): self[key] = value
    def as_dict(self): return dict(self)
    def check_permission(self, action):
        if not self.flags.ignore_permissions and not self._env.allowed(self.doctype, action, doc=self):
            raise PermissionError(f'{action.title()} permission denied on {self.doctype}')
    def insert(self, ignore_permissions=None, **kwargs):
        if ignore_permissions is not None: self.flags.ignore_permissions = ignore_permissions
        self.check_permission('create')
        self.name = self.name or self._env.next_name(self.doctype)
        self.docstatus = self.docstatus or 0
        self._env.data.setdefault(self.doctype, {})[self.name] = self
        if self._env.fail_insert == self.doctype: raise ValueError('Controller failed after insert')
        return self
    def save(self, ignore_permissions=None):
        if ignore_permissions is not None: self.flags.ignore_permissions = ignore_permissions
        self.check_permission('write');return self
    def submit(self):
        self.check_permission('write');self.check_permission('submit');self.docstatus = 1
        if self.doctype == 'Purchase Order':
            self._env.cycle.db_set({'purchase_order':self.name,'purchase_status':'Ordered','status':'Ordered'})
        return self
    def db_set(self, field, value=None, **kwargs): self.update(field if isinstance(field,dict) else {field:value})
    def reload(self): return self
    def run_method(self, name): pass
    def get_items_and_operations_from_bom(self): self.required_items=[{}];self.operations=[]
    def append(self, key, value): self.setdefault(key, []).append(value)


class Database:
    def __init__(self, env): self.env=env;self.points={}
    def get_value(self, doctype, name, field, **kwargs):
        if isinstance(name,dict):
            row=next((r for r in self.env.data.get(doctype,{}).values() if all(
                r.get(k)<v[1] if isinstance(v,list) and v[0]=='<' else r.get(k)==v for k,v in name.items())),None)
        else: row=self.env.data.get(doctype,{}).get(name)
        return row.get(field) if row else None
    def get_single_value(self, doctype, field): return self.env.settings.get(field)
    def set_value(self, doctype, name, field, value=None, **kwargs): self.env.data[doctype][name].db_set(field,value)
    def savepoint(self, name): self.points[name]=copy.deepcopy(self.env.data)
    def rollback(self, save_point=None):
        snapshot=self.points[save_point]
        for doctype in list(self.env.data):
            for name in list(self.env.data[doctype]):
                if name not in snapshot.get(doctype,{}): del self.env.data[doctype][name]
        for doctype, rows in snapshot.items():
            for name, saved in rows.items():
                current=self.env.data.setdefault(doctype,{}).get(name)
                if current is None: self.env.data[doctype][name]=copy.deepcopy(saved)
                else: current.clear();current.update(copy.deepcopy(dict(saved)))


class Env:
    def __init__(self):
        self.data={};self.denied=set();self.company_denied=False;self.fail_insert=None;self.sequence=0
        self.settings={'maximum_purchase_automation':'Create and Submit Purchase Order','auto_submit_work_order':0,'maximum_auto_submit_po_value':0}
        self.frappe=types.ModuleType('frappe');self.frappe.session=types.SimpleNamespace(user='erp-user@example.com')
        self.db=Database(self);self.frappe.db=self.db;self.frappe.PermissionError=PermissionError
        self.frappe.get_doc=self.get_doc;self.frappe.new_doc=lambda d:self.get_doc({'doctype':d})
        self.frappe.get_single=lambda d:types.SimpleNamespace(**self.settings)
        self.frappe.has_permission=self.allowed;self.frappe.as_json=json.dumps;self.frappe.parse_json=json.loads;self.frappe.get_traceback=lambda:'Fixture error traceback'
        self.frappe.throw=lambda msg,exc=ValueError:(_ for _ in ()).throw(exc(msg))
        self.frappe.only_for=lambda roles:None
        self.master=self.add('CFG Kanban Master','MASTER',control_type='Purchase Replenishment',purchase_execution_mode='Create Draft Purchase Order',auto_submit_material_request=1,
            item_code='ITEM',company='A',destination_warehouse='WAREHOUSE',default_supplier='SUPPLIER',purchase_uom='Nos',minimum_order_qty=0,purchase_order_multiple=0,supplier_pack_size=0,operation_profiles=[])
        self.card=self.add('CFG Kanban Card','CARD',current_state='Signal Created',active_cycle='CYCLE')
        self.cycle=self.add('CFG Kanban Cycle','CYCLE',kanban_master='MASTER',kanban_card='CARD',signal='SIGNAL',status='Signalled',company='A')
        self.signal=self.add('CFG Kanban Signal','SIGNAL',kanban_master='MASTER',kanban_card='CARD',kanban_cycle='CYCLE',status='Waiting Approval',requested_qty=5)
        common=dict(frappe=self.frappe,json=json,cint=lambda x:int(x or 0),flt=lambda x:float(x or 0),now_datetime=lambda:dt.datetime(2026,12,4,10),
            add_to_date=lambda x,**k:x+dt.timedelta(**k),record=lambda *a,**k:self.add('CFG Kanban Event',self.next_name('EVENT'),event_type=a[0]),
            set_cycle_state=lambda c,s,**k:c.db_set('status',s),transition_card=lambda c,s,**k:(self.card if isinstance(c,str) else c).db_set('current_state',s),
            get_item_purchase_uom=lambda *a:{'purchase_uom':'Nos','stock_uom':'Nos','conversion_factor':1},
            calculate_purchase_quantities=lambda qty,*a:{'purchase_qty':qty,'stock_qty':qty},canonical_key=lambda *a:':'.join(map(str,a)),insert_once=self.once,
            get_item_details=lambda item:{},apply_master_material_flow=lambda *a:None)
        self.permissions=load('services/replenishment_permissions.py',common)
        self.gateway=load('integrations/erp_gateway.py',common)
        self.gateway.HANDLERS.update({'Create Material Request':self.gateway.create_material_request,'Create Purchase Order':self.gateway.create_purchase_order,'Create Work Order':self.gateway.create_work_order,'Create Stock Entry':self.gateway.create_stock_entry})
        self.purchase=load('services/purchase_replenishment.py',dict(common,assert_release_permissions=self.permissions.assert_release_permissions,require=self.permissions.require,execute_command=self.gateway.execute_command))
        self.trigger=load('services/triggers.py',dict(common,assert_release_permissions=self.permissions.assert_release_permissions))
        self.operator=load('api/operator.py',dict(common,assert_gate_open=lambda *a:None,execute_command=self.gateway.execute_command,
            create_material_request_command=self.purchase.create_material_request_command,create_work_order_command=self.trigger.create_work_order_command,
            continue_purchase_execution=self.purchase.continue_purchase_execution,purchase_execution_status=self.purchase.purchase_execution_status),names={'approve_signal'})
        mapper=types.ModuleType('erpnext.stock.doctype.material_request.material_request')
        mapper.make_purchase_order=lambda name:self.get_doc({'doctype':'Purchase Order','company':'A','grand_total':50})
        production=types.ModuleType('cfg_kanban.services.production_material_flow');production.apply_master_material_flow=lambda *a:None
        receipt_mapper=types.ModuleType('erpnext.buying.doctype.purchase_order.purchase_order')
        receipt_mapper.make_purchase_receipt=lambda name:self.get_doc({'doctype':'Purchase Receipt','company':'A','items':[Doc(self,{'purchase_order_item':'POI'})]})
        self.modules=patch.dict(sys.modules,{m.__name__:m for m in [self.frappe,self.permissions,self.purchase,mapper,production,receipt_mapper]});self.modules.start()
    def close(self): self.modules.stop()
    def allowed(self, doctype, ptype='read', doc=None, **kwargs):
        return (doctype,ptype) not in self.denied and not (self.company_denied and doc and doc.get('company')=='A')
    def next_name(self, doctype): self.sequence+=1;return doctype.replace(' ','-')+'-'+str(self.sequence)
    def add(self, doctype, name, **values):
        doc=Doc(self,dict(doctype=doctype,name=name,docstatus=0,**values));self.data.setdefault(doctype,{})[name]=doc;return doc
    def get_doc(self, doctype, name=None):
        return Doc(self,doctype) if isinstance(doctype,dict) else self.data[doctype][name]
    def once(self, doc, key, **kwargs):
        existing=next((r for r in self.data.get(doc.doctype,{}).values() if r.get('idempotency_key')==key),None)
        if existing:return existing,False
        doc.idempotency_key=key;return doc.insert(),True
    def command(self, kind, payload):
        return self.add('CFG ERP Command',self.next_name('CMD'),command_type=kind,kanban_cycle='CYCLE',source_signal='SIGNAL',status='Pending',target_doctype={'Create Stock Entry':'Stock Entry','Create Purchase Order':'Purchase Order','Create Material Request':'Material Request','Create Work Order':'Work Order','Create Purchase Receipt':'Purchase Receipt'}[kind],request_payload=json.dumps(payload))
    def release(self): return self.operator.approve_signal('SIGNAL')
    def request(self):
        doc=self.add('Material Request','MR',company='A');doc.docstatus=1;self.cycle.material_request=doc.name;self.cycle.purchase_status='Material Requested';return doc


class ReplenishmentPermissions(unittest.TestCase):
    def setUp(self): self.e=Env();self.addCleanup(self.e.close)
    def test_denied_po_create_does_not_release_signal_cycle_card_or_create_mr(self):
        self.e.denied.add(('Purchase Order','create'));before=copy.deepcopy(self.e.data)
        with self.assertRaisesRegex(PermissionError,'Create permission on Purchase Order'): self.e.release()
        self.assertEqual(self.e.data,before)
    def test_missing_mr_create_submit_and_po_submit_are_rejected_before_release(self):
        for doctype,action in [('Material Request','create'),('Material Request','write'),('Material Request','submit'),('Purchase Order','write'),('Purchase Order','submit')]:
            self.e.master.purchase_execution_mode='Create and Submit Purchase Order';self.e.denied={(doctype,action)}
            with self.assertRaises(PermissionError):self.e.release()
            self.assertEqual(self.e.signal.status,'Waiting Approval');self.assertEqual(self.e.cycle.status,'Signalled');self.assertNotIn('Material Request',self.e.data)
    def test_mr_only_does_not_require_po_permissions(self):
        self.e.master.purchase_execution_mode='Material Request Only';self.e.denied.add(('Purchase Order','create'))
        result=self.e.release();self.assertEqual(result['purchase_execution']['status'],'Material Requested')
        self.assertEqual(len(self.e.data['Material Request']),1);self.assertNotIn('Purchase Order',self.e.data)
    def test_draft_po_does_not_require_submit_and_duplicate_approval_creates_nothing(self):
        self.e.denied.add(('Purchase Order','submit'));result=self.e.release()
        self.assertEqual(result['purchase_execution']['status'],'Purchase Order Draft');self.assertFalse(result['purchase_execution']['attention_required'])
        self.assertEqual(self.e.get_doc('Purchase Order',self.e.cycle.purchase_order).docstatus,0)
        before=copy.deepcopy(self.e.data);self.assertTrue(self.e.release()['duplicate']);self.assertEqual(self.e.data,before)
    def test_work_order_create_and_submit_are_checked_before_signal_release(self):
        self.e.master.control_type='Production'
        for action in ('create','write','submit'):
            self.e.denied={('Work Order',action)};self.e.settings['auto_submit_work_order']=1
            with self.assertRaises(PermissionError):self.e.release()
            self.assertEqual(self.e.signal.status,'Waiting Approval');self.assertNotIn('Work Order',self.e.data)
    def test_controller_failure_after_po_insert_rolls_back_po_but_keeps_mr_and_audit(self):
        self.e.fail_insert='Purchase Order';result=self.e.release()['purchase_execution']
        self.assertTrue(result['attention_required']);self.assertIn('Controller failed',result['error'])
        self.assertEqual(self.e.cycle.status,'Purchase Attention Required');self.assertEqual(len(self.e.data['Material Request']),1)
        self.assertFalse(self.e.data.get('Purchase Order'));self.assertFalse(self.e.cycle.purchase_order)
        failed=[c for c in self.e.data['CFG ERP Command'].values() if c.command_type=='Create Purchase Order']
        self.assertEqual(failed[0].status,'Failed');self.assertTrue(failed[0].last_error)
        self.assertTrue(any(e.event_type=='Purchase Automation Attention Required' for e in self.e.data['CFG Kanban Event'].values()))
    def test_authorized_retry_reuses_mr_cycle_and_failed_command_without_duplicate_po(self):
        self.e.fail_insert='Purchase Order';self.e.release();command_ids=set(self.e.data['CFG ERP Command'])
        self.e.fail_insert=None;result=self.e.purchase.continue_purchase_execution('CYCLE')
        self.assertEqual(result['status'],'Purchase Order Draft');self.assertFalse(result['attention_required']);self.assertEqual(self.e.signal.error_message,'')
        again=self.e.purchase.continue_purchase_execution('CYCLE');self.assertEqual(again['purchase_order'],result['purchase_order'])
        self.assertEqual(len(self.e.data['Purchase Order']),1);self.assertEqual(len(self.e.data['Material Request']),1);self.assertEqual(set(self.e.data['CFG ERP Command']),command_ids)
    def test_existing_mr_permission_failure_is_visible_and_resumable_on_same_cycle(self):
        self.e.request();self.e.denied.add(('Purchase Order','create'))
        result=self.e.purchase.continue_purchase_execution('CYCLE')
        self.assertTrue(result['attention_required']);self.assertTrue(result['permission_denied']);self.assertEqual(result['material_request'],'MR')
        self.assertNotIn('Purchase Order',self.e.data);self.e.denied.clear()
        self.assertEqual(self.e.purchase.continue_purchase_execution('CYCLE')['status'],'Purchase Order Draft')
    def test_value_ceiling_attention_is_not_reported_as_successful_draft(self):
        self.e.master.purchase_execution_mode='Create and Submit Purchase Order';self.e.settings['maximum_auto_submit_po_value']=10
        result=self.e.release()['purchase_execution'];self.assertTrue(result['attention_required']);self.assertEqual(result['status'],'Purchase Attention Required');self.assertEqual(result['docstatus'],0)
    def test_replaying_over_limit_result_never_clears_attention_or_rewrites_audit(self):
        self.e.master.purchase_execution_mode='Create and Submit Purchase Order';self.e.settings['maximum_auto_submit_po_value']=10
        self.e.release();self.e.purchase.continue_purchase_execution('CYCLE')
        before=copy.deepcopy(self.e.data['CFG ERP Command'])
        result=self.e.purchase.continue_purchase_execution('CYCLE')
        self.assertTrue(result['attention_required']);self.assertIn('exceeds',result['error'])
        self.assertEqual(self.e.data['CFG ERP Command'],before);self.assertEqual(len(self.e.data['Purchase Order']),1)

    def test_submitting_existing_draft_needs_write_submit_but_not_new_create(self):
        self.e.release();self.e.master.purchase_execution_mode='Create and Submit Purchase Order';self.e.denied.add(('Purchase Order','create'))
        result=self.e.purchase.continue_purchase_execution('CYCLE');self.assertEqual(result['status'],'Ordered');self.assertEqual(result['docstatus'],1)
        self.assertEqual(len(self.e.data['Purchase Order']),1)
    def test_denied_target_document_company_rolls_back_gateway_insert(self):
        cmd=self.e.command('Create Stock Entry',{'company':'A'});self.e.company_denied=True
        with self.assertRaises(PermissionError):self.e.gateway.execute_command(cmd.name)
        self.assertEqual(cmd.status,'Failed');self.assertNotIn('Stock Entry',self.e.data)
    def test_direct_gateway_cannot_create_stock_entry_without_native_create(self):
        self.e.denied.add(('Stock Entry','create'));cmd=self.e.command('Create Stock Entry',{'company':'A'})
        with self.assertRaises(PermissionError):self.e.gateway.execute_command(cmd.name)
        self.assertNotIn('Stock Entry',self.e.data)
    def test_direct_po_submit_denial_rolls_back_new_draft_and_cycle_link(self):
        self.e.request();self.e.denied.add(('Purchase Order','submit'))
        cmd=self.e.command('Create Purchase Order',{'material_request':'MR','supplier':'SUPPLIER','mode':'Create and Submit Purchase Order'})
        with self.assertRaises(PermissionError):self.e.gateway.execute_command(cmd.name)
        self.assertFalse(self.e.data.get('Purchase Order'));self.assertFalse(self.e.cycle.purchase_order);self.assertEqual(self.e.cycle.material_request,'MR')
    def test_direct_purchase_receipt_cannot_bypass_create(self):
        self.e.denied.add(('Purchase Receipt','create'))
        cmd=self.e.command('Create Purchase Receipt',{'purchase_order':'PO','purchase_order_item':'POI','delivered_qty':1,'accepted_qty':1})
        with self.assertRaises(PermissionError):self.e.gateway.create_purchase_receipt(cmd,json.loads(cmd.request_payload))
        self.assertNotIn('Purchase Receipt',self.e.data)
    def test_completed_command_replay_still_requires_read(self):
        cmd=self.e.command('Create Stock Entry',{'company':'A'});self.e.gateway.execute_command(cmd.name)
        self.e.denied.add(('Stock Entry','read'))
        with self.assertRaises(PermissionError):self.e.gateway.execute_command(cmd.name)
        self.assertEqual(len(self.e.data['Stock Entry']),1)
    def test_cancelled_cycle_retry_creates_no_documents(self):
        self.e.cycle.status='Cancelled'
        with self.assertRaises(ValueError):self.e.purchase.continue_purchase_execution('CYCLE')
        self.assertNotIn('Purchase Order',self.e.data)
    def test_completed_signal_replay_preserves_attention_in_response(self):
        self.e.fail_insert='Purchase Order';self.e.release();result=self.e.release()
        self.assertTrue(result['duplicate']);self.assertTrue(result['purchase_execution']['attention_required']);self.assertFalse(self.e.data.get('Purchase Order'))
    def test_delivery_notes_enforce_native_create_in_both_customer_and_intercompany_paths(self):
        for kind,func,build,source_type,source_field in [
            ('Create Customer Delivery Note','create_customer_delivery_note','build_customer_delivery_note','CFG Kanban Delivery Session','delivery_session'),
            ('Create Intercompany Delivery Note','create_intercompany_delivery_note','build_intercompany_delivery_note','CFG Kanban Movement Manifest','movement_manifest')]:
            self.e.add(source_type,'SOURCE',company='A')
            setattr(self.e.gateway,build,lambda *a,**k:self.e.get_doc({'doctype':'Delivery Note','company':'A'}))
            cmd=self.e.command('Create Stock Entry',{});cmd[source_field]='SOURCE'
            self.e.denied.add(('Delivery Note','create'))
            with self.assertRaises(PermissionError):getattr(self.e.gateway,func)(cmd,{})
            self.assertNotIn('Delivery Note',self.e.data)
    def test_native_job_card_write_denial_rolls_back_timer_and_does_not_start_job(self):
        job=self.e.add('Job Card','JC',status='Open',time_logs=[])
        self.e.gateway.HANDLERS['Start Job Card']=self.e.gateway.start_job_card
        cmd=self.e.command('Create Stock Entry',{'job_card':'JC'});cmd.command_type='Start Job Card';cmd.target_doctype='Job Card'
        self.e.denied.add(('Job Card','write'))
        with self.assertRaises(PermissionError):self.e.gateway.execute_command(cmd.name)
        self.assertFalse(job.time_logs);self.assertEqual(job.status,'Open');self.assertEqual(cmd.status,'Failed')
    def test_permission_checks_cannot_be_skipped_by_a_permission_bypass_flag_on_an_insert(self):
        self.e.denied.add(('Stock Entry','create'))
        doc=self.e.get_doc({'doctype':'Stock Entry','company':'A'});doc.flags.ignore_permissions=True
        with self.assertRaises(PermissionError):doc.insert(ignore_permissions=False)
        self.assertNotIn('Stock Entry',self.e.data)

    def test_result_read_denial_cannot_leave_an_unreadable_new_erp_document(self):
        self.e.denied.add(('Stock Entry','read'));cmd=self.e.command('Create Stock Entry',{'company':'A'})
        with self.assertRaises(PermissionError):self.e.gateway.execute_command(cmd.name)
        self.assertFalse(self.e.data.get('Stock Entry'));self.assertEqual(cmd.status,'Failed')
    def test_signal_rollback_checks_all_native_reversals_before_changing_any_record(self):
        self.e.request();self.e.cycle.work_order='WO';self.e.add('Work Order','WO',company='A')
        self.e.db.exists=lambda doctype,name:name in self.e.data.get(doctype,{})
        service=load('services/signal_cancellation.py',{'frappe':self.e.frappe},names={'cancel_and_rollback'})
        self.e.denied.add(('Material Request','cancel'));before=copy.deepcopy(self.e.data)
        with self.assertRaises(PermissionError):service.cancel_and_rollback('SIGNAL','Mistaken release')
        self.assertEqual(self.e.data,before)
    def test_controlled_work_order_cancel_permission_is_checked_before_unlinking_audit(self):
        order=self.e.add('Work Order','WO',company='A');order.docstatus=1
        job=self.e.add('Job Card','JC',work_order='WO');job.docstatus=2
        self.e.frappe.get_all=lambda *a,**k:[job]
        service=load('services/production_cancellation.py',{'frappe':self.e.frappe,'cint':lambda x:int(x or 0)},names={'_cancel_work_order_preserving_job_card_audit'})
        order.flags.ignore_permissions=True;self.e.denied.add(('Work Order','cancel'))
        with self.assertRaises(PermissionError):service._cancel_work_order_preserving_job_card_audit(order)
        self.assertEqual(job.work_order,'WO');self.assertEqual(order.docstatus,1)

    def test_retry_under_reduced_policy_never_executes_old_stronger_automation(self):
        self.e.master.purchase_execution_mode='Create and Submit Purchase Order';self.e.fail_insert='Purchase Order';self.e.release()
        failed=next(c for c in self.e.data['CFG ERP Command'].values() if c.command_type=='Create Purchase Order')
        original=failed.request_payload
        self.e.fail_insert=None;self.e.master.purchase_execution_mode='Create Draft Purchase Order';self.e.denied.add(('Purchase Order','submit'))
        result=self.e.purchase.continue_purchase_execution('CYCLE')
        self.assertEqual(result['docstatus'],0);self.assertEqual(result['status'],'Purchase Order Draft')
        self.assertEqual(failed.request_payload,original);self.assertEqual(failed.status,'Failed')
        self.assertEqual(len(self.e.data['Purchase Order']),1)

    def test_gateway_never_ignores_native_create_or_write_permissions(self):
        paths=['integrations/erp_gateway.py','services/operation_material_runs.py','services/material_quantity_control.py','services/production_material_flow.py','services/wip_bin_loads.py','services/certificate_process.py']
        for path in paths:
            for call in ast.walk(ast.parse((ROOT/path).read_text())):
                if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr in ('insert','save'):
                    if path!='integrations/erp_gateway.py' and not (isinstance(call.func.value,ast.Name) and call.func.value.id=='entry'):continue
                    self.assertFalse(any(k.arg=='ignore_permissions' and isinstance(k.value,ast.Constant) and k.value.value is True for k in call.keywords),path)

if __name__=='__main__':unittest.main()
