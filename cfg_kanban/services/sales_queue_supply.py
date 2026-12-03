"""Scoped supply projections for the delivery queue; not a warehouse stock panel.

Allocation audit identities are deduplicated, delivered/pending/refused/cancelled
parts are removed, and only canonical ready Plan states count as allocated-ready.
Unallocated hints are conservative physical quantities, not a picking promise.
"""
from collections import defaultdict
import math
import frappe
from cfg_kanban.services.sales_delivery_queue import QueueScopeTooLarge

PLAN='CFG Kanban Dispatch Plan'
LINE='CFG Kanban Dispatch Plan Line'
ALLOC='CFG Kanban Dispatch Allocation'
DELIVERY='CFG Kanban Delivery Allocation'
READY={'Ready for Vehicle','Ready for Fulfilment','Vehicle Claimed','Loading','Ready to Dispatch','Dispatch Pending','Loaded'}
LIVE_DELIVERY={'Reserved','Delivery Pending','Exception'}
HOLD={'Held','Transferred Hold','Recovery Reserved'}


def num(value):
    result=float(value or 0)
    if not math.isfinite(result):
        frappe.throw('Invalid stock supply quantity')
    return result


def enrich(rows, profile, user, dependencies, warnings, day, read, item_lines=None):
    """Use the same native read adapter/cache dependencies as the order provider."""
    def query(doctype, fields, filters, limit=5000, parent=None, complete=False):
        result=read(doctype,fields,filters,user,dependencies,limit,parent=parent)
        # A partial reservation view must never inflate the free-stock hint.
        # Only a count is inspected internally; no hidden record is returned.
        if complete and len(result)!=frappe.db.count(doctype,filters):
            frappe.throw('Supply requires complete visibility of its scoped reservations',frappe.PermissionError)
        return result
    try:
        plans=query(PLAN,['name','company','sales_order','state','source_warehouse','vehicle_warehouse',
            'prepared_stock_commitment','dispatch_review_state','fulfilment_status','stop_cancellation','office_delivery_trip'],
            {'company':profile.company},limit=2000,complete=True)
        plan_map={p.name:p for p in plans}
        sources=query(ALLOC,['name','dispatch_plan','dispatch_plan_line','allocation_kind','handling_unit','item_code',
            'stock_uom','batch_no','allocated_qty','source_warehouse','state','load_confirmed'],
            {'source_company':profile.company,'state':['in',['Reserved','Loaded']]},complete=True)
        tags=query('CFG Kanban Handling Unit',['name','inventory_company','item_code','stock_uom','batch_no','current_warehouse','current_qty','identity_state','quality_state','expiry_date'],
            {'name':['in',[s.handling_unit for s in sources if s.handling_unit] or ['__none__']], 'inventory_company':profile.company},complete=True) if any(s.handling_unit for s in sources) else []
        batches=query('Batch',['name','item','expiry_date','disabled'],
            {'name':['in',sorted({s.batch_no for s in sources if s.batch_no})]},complete=True) if any(s.batch_no for s in sources) else []
        if any(s.dispatch_plan not in plan_map for s in sources):
            frappe.throw('Supply Plan scope is incomplete',frappe.PermissionError)
        picked=query(DELIVERY,['name','dispatch_allocation','handling_unit','item_code','stock_uom','allocated_qty','delivered_qty','source_warehouse','state'],
            {'dispatch_allocation':['in',[s.name for s in sources] or ['__none__']], 'state':['in',['Reserved','Delivery Pending','Exception','Delivered']]},complete=True)
        outcome_headers=query('CFG Kanban Delivery Outcome',['name','company'],{'company':profile.company},complete=True)
        refused=query('CFG Kanban Delivery Outcome Line',['name','parent','dispatch_allocation','handling_unit','item_code','stock_uom','refused_qty','stock_state','current_warehouse'],
            {'parent':['in',[r.name for r in outcome_headers] or ['__none__']]},parent='CFG Kanban Delivery Outcome',complete=True)
        cancel_headers=query('CFG Kanban Route Change Request',['name','company'],{'company':profile.company},complete=True)
        cancelled=query('CFG Kanban Cancelled Stop Stock',['name','parent','dispatch_allocation','handling_unit','item_code','stock_uom','qty','stock_state','current_warehouse'],
            {'parent':['in',[r.name for r in cancel_headers] or ['__none__']]},parent='CFG Kanban Route Change Request',complete=True)
        lines=query(LINE,['name','parent','sales_order','sales_order_item','office_stop_key','item_code','stock_uom','cancelled_before_loading'],
            {'parent':['in',list(plan_map) or ['__none__']]},parent=PLAN,complete=True)
        stops=query('CFG Kanban Route Stop',['name','dispatch_plan','office_stop_key','state','fulfilment_status','stop_cancellation'],
            {'company':profile.company,'dispatch_plan':['in',list(plan_map) or ['__none__']]},complete=True)
    except (frappe.PermissionError, QueueScopeTooLarge):
        for row in rows:row['supply_note']='Supply visibility is restricted or its scope is too large';row['allocation_note']='Supply visibility is restricted or its scope is too large'
        warnings.append('Allocation-ready and unallocated supply are unavailable within this reader’s stock permissions or bounded scope.')
        return
    line_map={line.name:line for line in lines}
    tag_map={t.name:t for t in tags};batch_map={b.name:b for b in batches}
    stop_map={(s.dispatch_plan,s.office_stop_key):s for s in stops}
    used=defaultdict(float);refused_qty=defaultdict(float);cancelled_qty=defaultdict(float)
    for p in picked:used[p.dispatch_allocation]+=num(p.delivered_qty if p.state=='Delivered' else p.allocated_qty)
    for r in refused:refused_qty[r.dispatch_allocation]+=max(0,num(r.refused_qty))
    for r in cancelled:cancelled_qty[r.dispatch_allocation]+=max(0,num(r.qty))
    remaining={s.name:max(0,num(s.allocated_qty)-used[s.name]-refused_qty[s.name]-cancelled_qty[s.name]) for s in sources}
    ready=defaultdict(float);places=defaultdict(set);ambiguous=set()
    duplicate_items=defaultdict(int);checked_manual={};visible_pairs={(r['sales_order'],r['item_code']) for r in rows}
    for item in (item_lines or []):
        if num(item.qty)>0:duplicate_items[(item.parent,item.item_code)]+=1
    for s in sources:
        p=plan_map[s.dispatch_plan];line=line_map.get(s.dispatch_plan_line)
        if not line or line.cancelled_before_loading or p.state not in READY or p.dispatch_review_state or p.stop_cancellation:
            continue
        stop=stop_map.get((p.name,line.office_stop_key))
        if stop and (stop.stop_cancellation or stop.state in ('Completed','Cancelled','Skipped','Exception') or stop.fulfilment_status=='Completed'):
            continue
        if not stop and p.fulfilment_status in ('Completed','Closed Incomplete','Exception'):
            continue
        order=line.sales_order or p.sales_order
        if not order or not line.sales_order_item or s.item_code!=line.item_code or s.stock_uom!=line.stock_uom:
            continue
        if not p.office_delivery_trip and (order,s.item_code) in visible_pairs:
            pair=(order,s.item_code)
            if pair not in checked_manual:
                checked_manual[pair]=frappe.db.count('Sales Order Item',{'parent':order,'item_code':s.item_code,'qty':['>',0]})
            if duplicate_items[pair]!=1 or checked_manual[pair]!=1:
                ambiguous.add((order,line.sales_order_item));continue
        if s.state=='Loaded' and not s.load_confirmed:
            continue
        if s.allocation_kind not in ('Tagged Stock','Untagged ERP Stock') or bool(s.handling_unit)!=(s.allocation_kind=='Tagged Stock'):continue
        amount=remaining[s.name]
        if s.batch_no:
            batch=batch_map.get(s.batch_no)
            if not batch or batch.item!=s.item_code or batch.disabled or batch.expiry_date and str(batch.expiry_date)[:10]<str(day):continue
        if s.handling_unit:
            tag=tag_map.get(s.handling_unit)
            expected_warehouse=(p.vehicle_warehouse or p.source_warehouse) if s.state=='Loaded' else s.source_warehouse
            if not tag or tag.current_warehouse!=expected_warehouse or (tag.batch_no or '')!=(s.batch_no or '') or tag.identity_state!='Active' or tag.quality_state!='Released' or tag.item_code!=s.item_code or tag.stock_uom!=s.stock_uom or tag.expiry_date and str(tag.expiry_date)[:10]<str(day):continue
            amount=min(amount,max(0,num(tag.current_qty)))
        ready[(order,line.sales_order_item,s.item_code,s.stock_uom)]+=amount
        if amount>0:places[(order,line.sales_order_item,s.item_code,s.stock_uom)].add(p.vehicle_warehouse or p.source_warehouse if s.state=='Loaded' else s.source_warehouse)
    for row in rows:
        key=(row['sales_order'],row['name'],row['item_code'],row['stock_uom'])
        if (row['sales_order'],row['name']) in ambiguous:
            row['allocation_note']='Repeated Item needs exact office order-line allocation'
        else:
            factor=num(row['conversion_factor'])
            row['ready_qty']=0 if row['order_status']=='On Hold' else min(row['outstanding_qty'],ready[key]/factor)
            if row['order_status']=='On Hold':row['allocation_note']='Order is On Hold'
    # Keep general warehouse balances out of this queue. Only a small conservative
    # unallocated hint is attached to each line's explicitly selected warehouse.
    hints=_unallocated(rows,profile,day,query,plans,sources,picked,refused,cancelled,remaining)
    for row in rows:
        value,note,inconsistent=hints.get((row['item_code'],row['warehouse']), (None,'Select an explicit order Warehouse',False))
        key=(row['sales_order'],row['name'],row['item_code'],row['stock_uom'])
        if inconsistent and row.get('ready_qty') and places.get(key)=={row['warehouse']}:
            row['ready_qty']=None;row['allocation_note']='ERP stock and recorded commitments need reconciliation'
        factor=num(row['conversion_factor'])
        row['unallocated_qty']=value/factor if value is not None else None
        row['supply_note']=note


def _unallocated(rows,profile,day,query,plans,sources,picked,refused,cancelled,remaining):
    warehouses=sorted({r['warehouse'] for r in rows if r['warehouse']});items=sorted({r['item_code'] for r in rows})
    if not warehouses:return {}
    unknown={(r['item_code'],r['warehouse']):(None,'Unallocated supply is not verified',False) for r in rows}
    try:
        scope=query('Warehouse',['name','company'],{'name':['in',warehouses]},complete=True)
        if {r.name for r in scope if r.company==profile.company}!=set(warehouses):return unknown
        item_rows=query('Item',['name','has_batch_no','has_serial_no','is_stock_item'],{'name':['in',items]},complete=True)
        item_map={r.name:r for r in item_rows}
        bins=query('Bin',['name','warehouse','item_code','actual_qty'],{'warehouse':['in',warehouses],'item_code':['in',items]},complete=True)
        units=query('CFG Kanban Handling Unit',['name','inventory_company','current_warehouse','item_code','stock_uom','current_qty','available_qty','quality_state','identity_state','expiry_date'],
            {'inventory_company':profile.company,'current_warehouse':['in',warehouses],'item_code':['in',items],'identity_state':'Active'},complete=True)
        native=query('Stock Reservation Entry',['name','warehouse','item_code','reserved_qty','delivered_qty','status'],
            {'company':profile.company,'warehouse':['in',warehouses],'item_code':['in',items],'docstatus':1,'status':['not in',['Cancelled','Delivered']]},complete=True)
        # Independent untagged sales and all prepared commitments share these warehouses.
        loose=query(DELIVERY,['name','dispatch_allocation','item_code','source_warehouse','allocated_qty','state'],
            {'source_warehouse':['in',warehouses],'item_code':['in',items],'handling_unit':['is','not set'],'state':['in',list(LIVE_DELIVERY)]},complete=True)
    except (frappe.PermissionError, QueueScopeTooLarge):return unknown
    total=defaultdict(float);tagged=defaultdict(float);free_tags=defaultdict(float);reserved=defaultdict(float)
    for b in bins:total[(b.item_code,b.warehouse)]+=max(0,num(b.actual_qty))
    for u in units:
        key=(u.item_code,u.current_warehouse);tagged[key]+=max(0,num(u.current_qty))
        if u.quality_state=='Released' and (not u.expiry_date or str(u.expiry_date)[:10]>=str(day)):
            free_tags[key]+=max(0,min(num(u.current_qty),num(u.available_qty)))
    plan_map={p.name:p for p in plans}
    for s in sources:
        if s.handling_unit:continue
        p=plan_map[s.dispatch_plan]
        if s.state=='Reserved':reserved[(s.item_code,s.source_warehouse)]+=max(0,num(s.allocated_qty))
        elif p.prepared_stock_commitment:
            reserved[(s.item_code,p.vehicle_warehouse or p.source_warehouse)]+=remaining[s.name]
    for r in loose:reserved[(r.item_code,r.source_warehouse)]+=max(0,num(r.allocated_qty))
    for r in refused:
        if not r.handling_unit and r.stock_state in HOLD:reserved[(r.item_code,r.current_warehouse)]+=max(0,num(r.refused_qty))
    for r in cancelled:
        if not r.handling_unit and r.stock_state in ('Held for Return','Recovery Reserved'):reserved[(r.item_code,r.current_warehouse)]+=max(0,num(r.qty))
    native_reserved=defaultdict(float)
    for r in native:native_reserved[(r.item_code,r.warehouse)]+=max(0,num(r.reserved_qty)-num(r.delivered_qty))
    result={}
    for row in rows:
        key=(row['item_code'],row['warehouse']);item=item_map.get(row['item_code'])
        if not item or not item.is_stock_item:result[key]=(None,'Non-stock / bundle supply needs its component view',False);continue
        if item.has_batch_no or item.has_serial_no:
            result[key]=(None,'Batch / serial availability needs the separate stock view',False);continue
        if tagged[key]+reserved[key]>total[key]+0.000001:
            result[key]=(None,'Tag / reservation and ERP balances need reconciliation',True);continue
        physical=max(0,total[key]-tagged[key]-reserved[key])+free_tags[key]
        value=max(0,min(total[key],physical)-native_reserved[key])
        result[key]=(value,'Conservative physical supply after recorded ERP / Kanban reservations; not an order allocation',False)
    return result
