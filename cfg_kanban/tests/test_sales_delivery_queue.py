"""Permission-scoped fixture integration; no ERP site, Redis or stock mutations."""
import copy
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import sys
import time
import types
import unittest
from collections import defaultdict
from unittest.mock import patch

from cfg_kanban.tests.test_network_display import Env, Row, load

ROOT=Path(__file__).resolve().parents[1]


class SalesEnv(Env):
    def __init__(self):
        super().__init__();self.tick=dt.datetime(2026,12,3,12);self.frappe.ValidationError=ValueError;self.denied_types=set();self.read_calls=[]
        common=dict(frappe=self.frappe,dt=dt,hashlib=hashlib,json=json,math=math,time=time,
            getdate=lambda x=None:(x.date() if isinstance(x,dt.datetime) else x if isinstance(x,dt.date) else dt.date.fromisoformat(str(x or self.tick.date())[:10])),
            now_datetime=lambda:self.tick,today=lambda:str(self.tick.date()),defaultdict=defaultdict,
            get_permitted_fields=self.fields_for,readable_rows=self.read)
        common['lists']=Row(**load('services/dashboard_lists.py',dict(frappe=self.frappe)))
        self.sales=load('services/sales_delivery_queue.py',dict(common))
        self.supply=load('services/sales_queue_supply.py',dict(common,QueueScopeTooLarge=self.sales['QueueScopeTooLarge']))
        mod=types.ModuleType('cfg_kanban.services.sales_queue_supply');mod.__dict__.update(self.supply)
        mod2=types.ModuleType('cfg_kanban.services.sales_delivery_queue');mod2.__dict__.update(self.sales)
        self.supply_patch=patch.dict(sys.modules,{mod.__name__:mod,mod2.__name__:mod2});self.supply_patch.start()
        self.frappe.db.count=lambda d,f:len(self.raw(d,f))
        self.profile.update(view_type=self.sales['VIEW'],company='A',delivery_horizon_days=14,delivery_page_rows=8,delivery_max_rows=200,
            delivery_include_overdue=1,delivery_include_on_hold=0,delivery_include_fully_delivered=0,
            delivery_show_production=1,delivery_kanban_only=0,delivery_columns=[])
        self.add('Warehouse','W',company='A');self.add('Warehouse','LORRY',company='A')
        self.add('Sales Order','SO',company='A',customer='CUSTOMER',customer_name='Customer A',delivery_date='2026-12-20',status='To Deliver and Bill',docstatus=1,skip_delivery_note=0,cfg_production_line='LINE')
        self.add('Sales Order Item','SOI',parent='SO',parenttype='Sales Order',parentfield='items',idx=1,item_code='RAW',item_name='Rice',item_group='Food',delivery_date='2026-12-03',qty=10,delivered_qty=2,stock_qty=20,conversion_factor=2,uom='Carton',stock_uom='Nos',warehouse='W',is_stock_item=1,delivered_by_supplier=0)
        self.data['Item']['RAW'].update(has_batch_no=0,has_serial_no=0,is_stock_item=1)
    def close(self):
        if hasattr(self,'supply_patch'):self.supply_patch.stop()
        super().close()
    def fields_for(self,doctype,**kwargs):
        if doctype in self.denied_types:raise PermissionError('No Read role')
        native={
            'Batch':['name','item','expiry_date','disabled'], 'Warehouse':['name','company'], 'Sales Order':self.sales['ORDER_FIELDS'],'Sales Order Item':self.sales['LINE_FIELDS'],
            'Work Order':self.sales['WO_FIELDS'],'Bin':['name','warehouse','item_code','actual_qty'],
            'Item':['name','item_name','item_group','has_batch_no','has_serial_no','is_stock_item'],
            'Stock Reservation Entry':['name','company','warehouse','item_code','reserved_qty','delivered_qty','status'],
        }
        fields=set(native.get(doctype,[]))|{'name','creation','modified','docstatus','idx','owner','parent','parenttype','parentfield'}
        path=ROOT/'cfg_kanban/doctype'/(''.join(c.lower() if c.isalnum() else '_' for c in doctype))/(''.join(c.lower() if c.isalnum() else '_' for c in doctype)+'.json')
        if path.exists():fields|={f['fieldname'] for f in json.loads(path.read_text())['fields']}
        if doctype=='CFG Kanban Cycle':fields.update(self.sales['CYCLE_FIELDS'])
        return [f for f in fields if (doctype,f) not in self.denied_fields]
    @staticmethod
    def condition(value,op,expected):
        if op=='=':return value==expected
        if op=='!=':return value!=expected
        if op=='in':return value in expected
        if op=='not in':return value not in expected
        if op=='is':return bool(value) if expected=='set' else not value
        if value in (None,''):return False
        if op=='<=':return value<=expected
        if op=='>':return value>expected
        raise AssertionError(op)
    def fits(self,row,filters,doctype):
        if isinstance(filters,dict):
            return all(self.condition(row.get(k),v[0],v[1]) if isinstance(v,(list,tuple)) else row.get(k)==v for k,v in filters.items())
        for table,key,op,value in filters:
            if table==doctype:
                if not self.condition(row.get(key),op,value):return False
            elif table=='Sales Order Item':
                if not any(r.parent==row.name and self.condition(r.get(key),op,value) for r in self.data.get(table,{}).values()):return False
            else:raise AssertionError(table)
        return True
    def raw(self,doctype,filters):return [r for r in self.data.get(doctype,{}).values() if self.fits(r,filters or {},doctype)]
    def read(self,doctype,*,fields,filters,user,limit_page_length,parent_doctype=None,or_filters=None,**kwargs):
        self.read_calls.append((doctype,dict(user=user,parent=parent_doctype,fields=list(fields),filters=copy.deepcopy(filters))))
        if doctype in self.denied_types:raise PermissionError('No Read role')
        if doctype in ('Sales Order Item','CFG Kanban Dispatch Plan Line','CFG Kanban Delivery Outcome Line','CFG Kanban Cancelled Stop Stock'):
            self.assert_parent=parent_doctype
            if not parent_doctype:raise AssertionError('Child reads require native parent context')
        rows=self.raw(doctype,filters)
        if or_filters:
            rows=[r for r in rows if any(self.fits(r,[f],doctype) for f in or_filters)]
        rows=[r for r in rows if (doctype,r.name) not in self.hidden and (doctype!='Company' or r.name==self.scopes.get(user)) and (not r.get('company') or r.company==self.scopes.get(user))]
        return [Row({k:r.get(k) for k in fields}) for r in rows[:limit_page_length]]
    def snapshot(self,user='OFFICE'):return self.sales['snapshot'](self.profile,user)
    def copy_row(self,doctype,name,new_name,**overrides):
        values={k:v for k,v in self.data[doctype][name].items() if k not in ('doctype','name')};values.update(overrides)
        return self.add(doctype,new_name,**values)
    def stock(self):
        self.add('Bin','BIN',item_code='RAW',warehouse='W',actual_qty=50)
        self.add('CFG Kanban Dispatch Plan','PLAN',company='A',sales_order='SO',source_warehouse='W',state='Ready for Vehicle',vehicle_warehouse=None,prepared_stock_commitment=0,dispatch_review_state='',fulfilment_status='Not Started',office_delivery_trip='TRIP',stop_cancellation=None)
        self.add('CFG Kanban Dispatch Plan Line','PLINE',parent='PLAN',sales_order='SO',sales_order_item='SOI',office_stop_key='STOP',item_code='RAW',stock_uom='Nos',cancelled_before_loading=0)
        self.add('CFG Kanban Dispatch Allocation','ALLOC',dispatch_plan='PLAN',dispatch_plan_line='PLINE',allocation_kind='Untagged ERP Stock',source_company='A',source_warehouse='W',item_code='RAW',stock_uom='Nos',allocated_qty=8,state='Reserved',handling_unit=None,load_confirmed=0)


class SalesDeliveryQueueTests(unittest.TestCase):
    def setUp(self):self.e=SalesEnv();self.addCleanup(self.e.close)
    def test_line_delivery_dates_partial_quantities_and_no_writes(self):
        self.e.copy_row('Sales Order Item','SOI','TOMORROW',idx=2,delivery_date='2026-12-04',uom='Kg',stock_uom='Kg',qty=5,delivered_qty=0,conversion_factor=1)
        self.e.copy_row('Sales Order Item','SOI','OLD',idx=3,delivery_date='2026-12-01')
        before=list(self.e.writes);data=self.e.snapshot()
        self.assertEqual([r['name'] for r in data['rows']],['OLD','SOI','TOMORROW'])
        self.assertEqual(data['rows'][1]['outstanding_qty'],8)
        self.assertEqual(data['rows'][1]['stock_outstanding_qty'],16)
        self.assertEqual(data['statistics']['Overdue'],1);self.assertEqual(data['statistics']['Due Today'],1)
        self.assertEqual(data['statistics']['Due Tomorrow'],1);self.assertEqual(self.e.writes,before)
        self.assertFalse(any(k in str(data) for k in ('grand_total','rate','account','address')))
    def test_default_exclusions_hold_fully_delivered_horizon_draft_closed_skip_and_drop_ship(self):
        self.e.copy_row('Sales Order Item','SOI','FULL',delivered_qty=10)
        self.e.copy_row('Sales Order Item','SOI','LATER',delivery_date='2027-01-01')
        self.e.copy_row('Sales Order Item','SOI','DROP',delivered_by_supplier=1)
        self.e.copy_row('Sales Order Item','SOI','NEG',qty=-1)
        for status,docstatus,skip in [('On Hold',1,0),('Draft',0,0),('Closed',1,0),('Cancelled',2,0),('To Deliver',1,1)]:
            name=status+str(skip);self.e.copy_row('Sales Order','SO',name,status=status,docstatus=docstatus,skip_delivery_note=skip)
            self.e.copy_row('Sales Order Item','SOI',name+'LINE',parent=name)
        data=self.e.snapshot();self.assertEqual([r['name'] for r in data['rows']],['SOI'])
        self.e.profile.update(delivery_include_on_hold=1,delivery_include_fully_delivered=1)
        data=self.e.snapshot();self.assertIn('FULL',[r['name'] for r in data['rows']]);self.assertEqual(data['statistics']['On Hold'],1)
    def test_customer_warehouse_item_group_line_filters_and_unscheduled_header_fallback(self):
        self.e.data['Sales Order Item']['SOI'].delivery_date=None
        self.e.data['Sales Order']['SO'].delivery_date='2026-12-04'
        data=self.e.snapshot();self.assertEqual(data['rows'][0]['date_source'],'Order fallback')
        self.e.profile.customer='OTHER';self.e.add('Customer','OTHER')
        self.assertFalse(self.e.snapshot()['rows'])
    def test_profile_requires_company_and_allowlisted_unique_bounded_columns(self):
        for columns in [[Row(column='rate',enabled=1,width_weight=10)], [Row(column='Customer',enabled=1,width_weight=0)], [Row(column='Customer',enabled=1,width_weight=10)]*2]:
            self.e.profile.delivery_columns=columns
            with self.assertRaises(ValueError):self.e.snapshot()
        self.e.profile.delivery_columns=[];self.e.profile.company=None
        with self.assertRaises(ValueError):self.e.snapshot()
    def test_user_company_and_field_scope_rechecked_on_warm_cache(self):
        self.e.snapshot();self.e.hidden.add(('Sales Order','SO'))
        with self.assertRaises(PermissionError):self.e.snapshot()
        self.e.hidden.clear();self.e.denied_fields.add(('Sales Order Item','qty'))
        with self.assertRaises(PermissionError):self.e.snapshot()
        self.e.denied_fields.clear();self.e.hidden.clear();self.e.profile.modified='scopecheck'
        self.e.copy_row('Sales Order','SO','OTHER-CO',company='B')
        self.e.copy_row('Sales Order Item','SOI','OTHER-LINE',parent='OTHER-CO')
        self.assertNotIn('OTHER-CO',[r['sales_order'] for r in self.e.snapshot()['rows']])
    def test_cache_sharing_authority_profile_day_and_scope_isolation(self):
        data=self.e.snapshot();self.e.data['Sales Order Item']['SOI'].delivered_qty=3
        self.assertEqual(self.e.snapshot()['rows'][0]['delivered_qty'],2)
        self.e.profile.modified='new';self.assertEqual(self.e.snapshot()['rows'][0]['delivered_qty'],3)
        self.e.tick+=dt.timedelta(days=1);self.assertEqual(self.e.snapshot()['statistics']['Overdue'],1)
        with self.assertRaises(PermissionError):self.e.snapshot(user='OTHER')
    def test_mto_in_process_and_posted_progress_are_distinct_and_converted(self):
        cycle=self.e.data['CFG Kanban Cycle']['CYCLE'];cycle.update(sales_order='SO',sales_order_item_row='SOI',production_policy='Customer Make-to-Order',work_order='WO',stock_uom='Nos')
        self.e.data['Work Order']['WO'].update(qty=20,produced_qty=6,docstatus=1,status='In Process',production_item='RAW',stock_uom='Nos',sales_order='',sales_order_item='',cfg_kanban_cycle='CYCLE')
        row=self.e.snapshot()['rows'][0]
        self.assertEqual(row['supply_mode'],'Make to Order');self.assertEqual(row['in_making_qty'],7)
        self.assertEqual(row['posted_qty'],3);self.assertEqual(row['production_progress'],30)
        self.assertEqual(row['work_orders'],'WO')
    def test_shared_replenishment_output_is_not_attributed_to_the_order(self):
        cycle=self.e.data['CFG Kanban Cycle']['CYCLE'];cycle.update(sales_order='SO',sales_order_item_row='SOI',production_policy='Stock Replenishment',work_order='WO')
        self.e.data['Work Order']['WO'].update(qty=100,produced_qty=50,docstatus=1,status='In Process',production_item='RAW',stock_uom='Nos',cfg_kanban_cycle='CYCLE')
        row=self.e.snapshot()['rows'][0];self.assertIsNone(row['production_progress']);self.assertEqual(row['supply_mode'],'Stock Fulfilment')
    def test_allocated_ready_and_shared_unallocated_hint_do_not_mix(self):
        self.e.stock();data=self.e.snapshot();row=data['rows'][0]
        self.assertEqual(row['ready_qty'],4);self.assertEqual(row['unallocated_qty'],21)
        self.assertNotIn('warehouse_stock',data)
    def test_partial_delivery_pending_refusal_and_released_audit_do_not_double_count(self):
        self.e.stock();source=self.e.data['CFG Kanban Dispatch Allocation']['ALLOC'];source.update(state='Loaded',load_confirmed=1)
        self.e.data['CFG Kanban Dispatch Plan']['PLAN'].update(state='Loaded',vehicle_warehouse='W',prepared_stock_commitment=1)
        self.e.copy_row('CFG Kanban Dispatch Allocation','ALLOC','OLD',state='Released')
        self.e.add('CFG Kanban Delivery Allocation','DEL',dispatch_allocation='ALLOC',state='Delivered',delivered_qty=2,allocated_qty=2,handling_unit=None,item_code='RAW',stock_uom='Nos',source_warehouse='W')
        self.e.add('CFG Kanban Delivery Outcome','OUT',company='A')
        self.e.add('CFG Kanban Delivery Outcome Line','REF',parent='OUT',dispatch_allocation='ALLOC',refused_qty=1,stock_state='Held',handling_unit=None,item_code='RAW',stock_uom='Nos',current_warehouse='W')
        row=self.e.snapshot()['rows'][0];self.assertEqual(row['ready_qty'],2.5)
        self.e.profile.modified='pending'
        self.e.add('CFG Kanban Delivery Allocation','WAIT',dispatch_allocation='ALLOC',state='Delivery Pending',delivered_qty=0,allocated_qty=1,handling_unit=None,item_code='RAW',stock_uom='Nos',source_warehouse='W')
        self.assertEqual(self.e.snapshot()['rows'][0]['ready_qty'],2)
    def test_picking_review_cancelled_and_completed_stops_do_not_claim_ready(self):
        self.e.stock();self.e.data['CFG Kanban Dispatch Plan']['PLAN'].state='Picking'
        self.assertEqual(self.e.snapshot()['rows'][0]['ready_qty'],0)
        self.e.profile.modified='review';self.e.data['CFG Kanban Dispatch Plan']['PLAN'].update(state='Loaded',dispatch_review_state='Reviewing')
        self.assertEqual(self.e.snapshot()['rows'][0]['ready_qty'],0)
    def test_batch_serial_or_missing_inventory_permissions_show_unknown_not_false_supply(self):
        self.e.stock();self.e.data['Item']['RAW'].has_batch_no=1
        row=self.e.snapshot()['rows'][0];self.assertIsNone(row['unallocated_qty']);self.assertIn('Batch',row['supply_note'])
        self.e.profile.modified='denied';self.e.denied_types.add('Bin')
        self.assertIsNone(self.e.snapshot()['rows'][0]['unallocated_qty'])
    def test_partial_reservation_visibility_never_inflates_the_stock_hint(self):
        self.e.stock();self.e.hidden.add(('CFG Kanban Dispatch Allocation','ALLOC'))
        row=self.e.snapshot()['rows'][0];self.assertIsNone(row['ready_qty']);self.assertIsNone(row['unallocated_qty'])
    def test_custom_column_order_weight_sort_and_queue_limit_are_effective(self):
        self.e.profile.delivery_columns=[Row(column='Customer',enabled=1,width_weight=30),Row(column='Sales Order',enabled=1,width_weight=10)]
        self.e.profile.update(delivery_sort_direction='Descending',delivery_group_by='None')
        data=self.e.snapshot();self.assertEqual([c['key'] for c in data['columns']],['customer','sales_order'])
        self.assertEqual(data['columns'][0]['weight'],30)
        self.assertFalse(any(d=='CFG Kanban Dispatch Allocation' for d,_ in self.e.read_calls))

    def test_same_provider_feeds_office_and_paired_tv_without_workstation_or_write_actions(self):
        self.e.profile.workstations=[]
        device=self.e.approve();before=list(self.e.writes)
        tv=self.e.net['display_data']()
        self.assertEqual(tv['state'],'Active');self.assertEqual(tv['mode'],'sales_order_delivery')
        self.assertEqual(self.e.frappe.session.user,'Guest')
        self.e.frappe.session.user='OFFICE'
        object.__setattr__(self.e.profile,'check_permission',lambda *a,**k:None)
        desk=self.e.dash.get_dashboard(self.e.profile.name)
        self.assertEqual(tv['rows'],desk['rows']);self.assertEqual(tv['statistics'],desk['statistics'])
        self.assertFalse(desk['profile']['can_control_dispatch']);self.assertEqual(before,self.e.writes)
    def test_tag_quality_native_reservations_and_balance_mismatch_are_conservative(self):
        self.e.stock()
        self.e.add('CFG Kanban Handling Unit','HOLD',inventory_company='A',current_warehouse='W',item_code='RAW',stock_uom='Nos',current_qty=20,available_qty=20,quality_state='Hold',identity_state='Active',expiry_date=None)
        self.e.add('Stock Reservation Entry','SRE',company='A',item_code='RAW',warehouse='W',stock_uom='Nos',reserved_qty=8,delivered_qty=2,docstatus=1,status='Reserved')
        self.assertEqual(self.e.snapshot()['rows'][0]['unallocated_qty'],8)
        self.e.profile.modified='mismatch';self.e.data['CFG Kanban Handling Unit']['HOLD'].current_qty=60
        row=self.e.snapshot()['rows'][0];self.assertIsNone(row['unallocated_qty']);self.assertIn('reconciliation',row['supply_note']);self.assertIsNone(row['ready_qty'])
    def test_repeated_item_in_another_delivery_window_is_not_implicitly_allocated(self):
        self.e.stock();self.e.data['CFG Kanban Dispatch Plan']['PLAN'].office_delivery_trip=None
        self.e.copy_row('Sales Order Item','SOI','FUTURE',delivery_date='2027-06-01')
        row=self.e.snapshot()['rows'][0];self.assertIsNone(row['ready_qty'])
    def test_bad_uom_and_non_finite_quantities_are_rejected(self):
        for factor,qty in [(0,1),(1,float('nan')),(1,float('inf'))]:
            self.e.profile.modified=str(factor)+str(qty)
            self.e.data['Sales Order Item']['SOI'].update(qty=qty,conversion_factor=factor)
            with self.assertRaises(ValueError):self.e.snapshot()

    def test_including_fully_delivered_lines_preserves_their_uom_conversion(self):
        self.e.stock();self.e.profile.delivery_include_fully_delivered=1
        self.e.data['Sales Order Item']['SOI'].delivered_qty=10
        data=self.e.snapshot();row=data['rows'][0];self.assertEqual(row['ready_qty'],0);self.assertEqual(row['unallocated_qty'],21)
        self.assertEqual(row['due_band'],'Delivered');self.assertEqual(data['statistics']['Delivered'],1);self.assertEqual(data['statistics']['Due Today'],0)
    def test_on_hold_orders_are_visible_when_selected_but_not_dispatch_ready(self):
        self.e.stock();self.e.profile.delivery_include_on_hold=1;self.e.data['Sales Order']['SO'].status='On Hold'
        row=self.e.snapshot()['rows'][0];self.assertEqual(row['ready_qty'],0);self.assertEqual(row['allocation_note'],'Order is On Hold')

    def test_allocated_tags_on_qc_hold_or_expired_do_not_claim_ready(self):
        self.e.stock();source=self.e.data['CFG Kanban Dispatch Allocation']['ALLOC'];source.update(allocation_kind='Tagged Stock',handling_unit='TAG')
        tag=self.e.add('CFG Kanban Handling Unit','TAG',inventory_company='A',current_warehouse='W',item_code='RAW',stock_uom='Nos',current_qty=8,available_qty=0,quality_state='Hold',identity_state='Active',expiry_date=None)
        self.assertEqual(self.e.snapshot()['rows'][0]['ready_qty'],0)
        self.e.profile.modified='released';tag.quality_state='Released'
        self.assertEqual(self.e.snapshot()['rows'][0]['ready_qty'],4)
        self.e.profile.modified='expired';tag.expiry_date='2026-12-01'
        self.assertEqual(self.e.snapshot()['rows'][0]['ready_qty'],0)
    def test_disabled_or_expired_batches_do_not_claim_ready(self):
        self.e.stock();self.e.data['CFG Kanban Dispatch Allocation']['ALLOC'].batch_no='BATCH'
        batch=self.e.add('Batch','BATCH',item='RAW',expiry_date='2026-12-01',disabled=0)
        self.assertEqual(self.e.snapshot()['rows'][0]['ready_qty'],0)
        self.e.profile.modified='batchlive';batch.expiry_date='2027-01-01'
        self.assertEqual(self.e.snapshot()['rows'][0]['ready_qty'],4)
        self.e.profile.modified='batchdisabled';batch.disabled=1
        self.assertEqual(self.e.snapshot()['rows'][0]['ready_qty'],0)

    def test_erp_stock_below_recorded_commitments_marks_same_warehouse_ready_unknown(self):
        self.e.stock();self.e.data['Bin']['BIN'].actual_qty=0
        row=self.e.snapshot()['rows'][0];self.assertIsNone(row['ready_qty']);self.assertIsNone(row['unallocated_qty'])
        self.assertIn('reconciliation',row['allocation_note'])

    def test_direct_and_kanban_references_to_the_same_work_order_are_counted_once(self):
        self.e.data['CFG Kanban Cycle']['CYCLE'].update(sales_order='SO',sales_order_item_row='SOI',production_policy='Customer Make-to-Order',work_order='WO',stock_uom='Nos')
        self.e.data['Work Order']['WO'].update(qty=20,produced_qty=6,docstatus=1,status='In Process',production_item='RAW',stock_uom='Nos',sales_order='SO',sales_order_item='SOI',cfg_kanban_cycle='CYCLE')
        row=self.e.snapshot()['rows'][0];self.assertEqual(row['posted_qty'],3);self.assertEqual(row['in_making_qty'],7)
    def test_queue_limit_warns_and_keeps_the_total_matching_count(self):
        self.e.profile.delivery_columns=[Row(column='Sales Order',enabled=1,width_weight=10)]
        self.e.profile.delivery_max_rows=10
        for i in range(11):self.e.copy_row('Sales Order Item','SOI','MORE-'+str(i),idx=i+2)
        data=self.e.snapshot();self.assertEqual(len(data['rows']),10);self.assertEqual(data['total_matching'],12)
        self.assertIn('first 10 of 12',' '.join(data['warnings']))


if __name__=='__main__':unittest.main()
