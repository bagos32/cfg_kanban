"""Read-only evidence review and immutable exceptions for exact, already-used draws.

Approval never edits a Work Order, Job Card, Material Draw, Handling Unit or stock.
Only normal native settlement can consume the original source quantity.
"""
import json
import math
from contextvars import ContextVar

import frappe
from frappe.utils import cint, flt, get_datetime, now_datetime
from cfg_kanban.services import supervisor_bridge as bridge
from cfg_kanban.services.events import record
from cfg_kanban.services.idempotency import canonical_key
from cfg_kanban.services.permission_bridge_model import fingerprint
from cfg_kanban.services.material_run_sources import component_scope

DOCTYPE = 'CFG Kanban Material Source Recovery'
DRAW = 'CFG Kanban Operation Material Draw'
CREATE = ContextVar('cfg_material_source_recovery_create', default=False)
EPS = 0.000001
IDENTITY = ('name','work_order','job_card','process_execution','kanban_cycle','kanban_master','operation',
            'material_flow_rule_row','item_code','batch_no','stock_uom','source_warehouse',
            'source_handling_unit','source_visible_code','physical_container','used_qty','drawn_on')


def _fail(message):
    frappe.throw(message)


def _identity(draw):
    return {key: str(draw.get(key)) if key == 'drawn_on' else draw.get(key) for key in IDENTITY}


def _order_cycle(cycle_name):
    cycle = frappe.get_doc('CFG Kanban Cycle', cycle_name)
    order = frappe.get_doc('Work Order', cycle.work_order)
    owner = frappe.get_doc('CFG Kanban Cycle', order.cfg_kanban_cycle)
    master = frappe.get_doc('CFG Kanban Master', owner.kanban_master)
    if (not order.get('cfg_kanban_controlled') or not order.skip_transfer or order.docstatus != 1
            or owner.work_order != order.name or master.company != order.company
            or master.control_type != 'Production' or cycle.work_order != order.name):
        _fail('Select the exact submitted Skip-WIP Kanban Work Order')
    return order, owner


def _authorize(order, cycle, draws, token, write=False):
    profile, session = bridge._operator(token, interactive=write)
    if not cint(profile.can_override):
        bridge._deny('Supervisor Override authority is required for material source recovery')
    contexts = []
    for draw in draws:
        execution = frappe.get_doc('CFG Kanban Process Execution', draw.process_execution)
        if (execution.job_card != draw.job_card or execution.kanban_cycle != draw.kanban_cycle
                or execution.operation != draw.operation or execution.kanban_master != draw.kanban_master
                or frappe.db.get_value('CFG Kanban Cycle', draw.kanban_cycle, 'work_order') != order.name):
            _fail('Material Draw execution / Cycle ownership does not match its Work Order')
        bridge._scope(profile, bridge._source(execution)[0], strict=True)
        contexts.append(execution)
    checks = [(order,'read'),(cycle,'read'),(cycle,'write')]
    for item in sorted({d.item_code for d in draws}):
        from cfg_kanban.services.material_quantity_control import _assert_material_visible
        _assert_material_visible(item)
        checks.append((frappe.get_doc('Item',item),'read'))
    for tag in sorted({d.source_handling_unit for d in draws}):
        checks.append((frappe.get_doc('CFG Kanban Handling Unit',tag),'read'))
    for batch in sorted({d.batch_no for d in draws if d.batch_no}):
        checks.append((frappe.get_doc('Batch',batch),'read'))
    for warehouse in sorted({d.source_warehouse for d in draws}):
        checks.append((frappe.get_doc('Warehouse',warehouse),'read'))
    if (bridge._company_allowed(order.company, session.terminal_user, 'Work Order')
            and all(frappe.has_permission(d.doctype,p,doc=d,user=session.terminal_user) for d,p in checks)
            and all(frappe.has_permission('Stock Entry',p,user=session.terminal_user) for p in ('read','create','submit'))):
        return profile, session, 'Native ERP Permissions'
    actor = bridge._actor(profile,session,cycle)
    for d,p in checks:
        bridge.require(actor,d.doctype,p,d)
    for p in ('read','create','submit'):
        bridge.require(actor,'Stock Entry',p)
    return profile, session, 'Mirrored ERP Roles'


def _draws(order, names=None, current=False):
    filters = {'work_order':order.name, 'used_qty':['>',EPS], 'status':['!=','Cancelled']}
    if names is not None:
        if not isinstance(names,list) or not names or len(names)>100 or len(set(names))!=len(names):
            _fail('Select a non-duplicate list of exact Material Draw IDs (maximum 100)')
        filters['name']=['in',names]
    if current and names:
        placeholders=','.join(['%s']*len(names))
        rows=frappe.db.sql('select * from `tabCFG Kanban Operation Material Draw` where work_order=%s '
            f'and name in ({placeholders}) and used_qty>0.000001 and status!=%s order by name for update',
            (order.name,*sorted(names),'Cancelled'),as_dict=True)
    else:
        rows = frappe.get_all(DRAW,filters=filters,fields=['*'],order_by='name',limit_page_length=0)
    if names is not None and {r.name for r in rows} != set(names):
        _fail('The selected draws no longer match this Work Order; refresh the review')
    return rows


def _scope(order, draw, completed=False, current=False):
    job=frappe.get_doc('Job Card',draw.job_card,for_update=current)
    if completed and (job.status!='Completed' or job.docstatus!=1):
        _fail('Complete and submit the original Job Card before recovering its used draws')
    if current and order.transfer_material_against=='Job Card':
        job.set('items',frappe.db.sql('select * from `tabJob Card Item` where parent=%s order by name for update',job.name,as_dict=True))
    scope=component_scope(order,draw.item_code,draw.operation,job)
    execution=frappe.get_doc('CFG Kanban Process Execution',draw.process_execution)
    rules=frappe.parse_json(execution.material_run_rules_json or '[]') or []
    matched=[r for r in rules if r.get('rule_row')==draw.material_flow_rule_row
        and r.get('item_code')==draw.item_code and r.get('operation')==draw.operation
        and r.get('stock_uom')==draw.stock_uom and r.get('scan_warehouse')==draw.source_warehouse]
    if len(matched)!=1:
        _fail('Original source draw does not match its snapshotted operation material rule')
    # Native input mapping does not carry operation identity. Never remap a component
    # with several different released ERP sources by guessing which native row it is.
    item_sources={r.source_warehouse for r in order.required_items if r.item_code==draw.item_code}
    if len(item_sources)!=1 or scope['stock_uom']!=draw.stock_uom:
        _fail('This recovery requires an unambiguous ERP source and Stock UOM for the exact component')
    return scope


def _sle_receipt(doctype, name, draw):
    doc=frappe.get_doc(doctype,name)
    if doc.docstatus!=1 or doc.company!=frappe.db.get_value('Work Order',draw.work_order,'company'):
        _fail('Source receipt is not submitted in the Work Order Company; reconcile stock and genealogy first')
    from cfg_kanban.services.stock_tag_reconciliation import _dimension
    dimension=_dimension()
    filters={'voucher_type':doctype,'voucher_no':name,'item_code':draw.item_code,
             'warehouse':draw.source_warehouse,'is_cancelled':0}
    certificate_set=frappe.db.get_value('CFG Kanban Handling Unit',draw.source_handling_unit,'process_certificate_set')
    if dimension:
        filters[dimension]=certificate_set or ['is','not set']
    rows=frappe.get_all('Stock Ledger Entry',filters=filters,
        fields=['name','actual_qty','batch_no','serial_and_batch_bundle','voucher_detail_no','posting_date','posting_time'],limit_page_length=0)
    total=0
    evidence=[]
    for row in rows:
        if flt(row.actual_qty)<=EPS:
            continue
        if row.serial_and_batch_bundle:
            batches=frappe.get_all('Serial and Batch Entry',filters={'parent':row.serial_and_batch_bundle},
                fields=['batch_no','qty'],limit_page_length=0)
            quantity=min(flt(row.actual_qty),sum(abs(flt(r.qty)) for r in batches if (r.batch_no or '')==(draw.batch_no or '')))
        else:
            quantity=flt(row.actual_qty) if (row.batch_no or '')==(draw.batch_no or '') else 0
        if quantity>EPS:
            if get_datetime(str(row.posting_date)+' '+str(row.posting_time or '00:00:00'))>get_datetime(draw.drawn_on):
                _fail('Source ERP receipt is later than the original draw; reconcile the physical history first')
            total+=quantity
            evidence.append(dict(name=row.name,qty=quantity,batch_no=draw.batch_no or '',detail=row.voucher_detail_no))
    if total<=EPS:
        _fail(f'No submitted positive ERP receipt for {draw.item_code} / {draw.batch_no or "No Batch"} in {draw.source_warehouse}; reconcile stock and genealogy first')
    return dict(doctype=doctype,name=name,qty=total,ledger=evidence,certificate_set=certificate_set if dimension else None)


def _movement_proof(draw, row):
    if row.reference_doctype!='Stock Entry':
        _fail('Later source warehouse movements need exact native Stock Entry genealogy before recovery')
    native=frappe.get_doc('Stock Entry',row.reference_name)
    company=frappe.db.get_value('Work Order',draw.work_order,'company')
    matches=[line for line in native.items if line.item_code==draw.item_code
        and line.s_warehouse==row.source_warehouse and line.t_warehouse==row.destination_warehouse
        and (line.get('batch_no') or '')==(draw.batch_no or '') and line.stock_uom==draw.stock_uom]
    quantity=sum(flt(line.get('transfer_qty') or flt(line.qty)*flt(line.get('conversion_factor') or 1)) for line in matches)
    if (native.docstatus!=1 or native.purpose!='Material Transfer' or native.company!=company
            or not math.isfinite(flt(row.stock_qty)) or flt(row.stock_qty)<=EPS or quantity+EPS<flt(row.stock_qty)):
        _fail('Source warehouse history does not match its submitted ERP transfer; reconcile genealogy first')
    return dict(name=row.name,reference_doctype=row.reference_doctype,reference_name=row.reference_name,
        source_warehouse=row.source_warehouse,destination_warehouse=row.destination_warehouse,stock_qty=flt(row.stock_qty))


def _tag_evidence(draw, current=False):
    unit=frappe.get_doc('CFG Kanban Handling Unit',draw.source_handling_unit,for_update=current)
    company=frappe.db.get_value('Work Order',draw.work_order,'company')
    expected=(draw.item_code,draw.stock_uom,company,draw.source_warehouse,draw.batch_no or '')
    actual=(unit.item_code,unit.stock_uom,unit.inventory_company,unit.current_warehouse,unit.batch_no or '')
    if actual!=expected or unit.handling_unit_id!=draw.source_visible_code:
        _fail(f'The original source tag {draw.source_visible_code} / {draw.item_code} records current Warehouse {unit.current_warehouse}, but draw {draw.name} used {draw.source_warehouse}; Item or Batch may also differ. Reconcile stock and genealogy first')
    if unit.identity_state!='Active' or unit.quality_state!='Released':
        _fail('Original source tag is not Active / Released; reconcile its controlled state first')
    captured=frappe.parse_json(draw.get('material_rotation_evidence') or '{}').get('certificate_source') or {}
    if captured and (captured.get('handling_unit')!=unit.name or (captured.get('certificate_set') or '')!=(unit.get('process_certificate_set') or '')):
        _fail('Source certification identity changed after the draw; reconcile its genealogy first')
    # A physical container must still hold the exact fill originally scanned.
    if draw.physical_container:
        from cfg_kanban.services.container_contents import production_output_content,validate_production_container_location
        container,content,_membership=production_output_content(draw.physical_container)
        validate_production_container_location(container,content)
        if content.name!=unit.name:
            _fail('The original physical container now has different contents')
    ledger=frappe.get_all('CFG Kanban Handling Unit Quantity Ledger',filters=[
        ['source_handling_unit','=',unit.name]],fields=['name','event_type','posting_datetime',
        'source_warehouse','destination_warehouse','reference_doctype','reference_name','source_qty_delta','stock_qty'],
        order_by='posting_datetime asc, creation asc',limit_page_length=0)
    inbound=frappe.get_all('CFG Kanban Handling Unit Quantity Ledger',filters={
        'destination_handling_unit':unit.name},fields=['name','event_type','posting_datetime','destination_warehouse',
        'reference_doctype','reference_name','destination_qty_delta','source_warehouse','stock_qty'],order_by='posting_datetime asc, creation asc',limit_page_length=0)
    history=sorted({r.name:r for r in [*ledger,*inbound]}.values(),key=lambda r:(str(r.posting_datetime),r.name))
    located=[row for row in history if row.get('destination_warehouse')]
    if located and located[-1].destination_warehouse!=unit.current_warehouse:
        _fail(f'Tag {unit.handling_unit_id} says {unit.current_warehouse}, but its last warehouse ledger records {located[-1].destination_warehouse}. A real controlled ERP and genealogy correction is required; do not edit the tag location directly.')
    movements=[_movement_proof(draw,row) for row in history
               if row.event_type=='Location Transfer' and get_datetime(row.posting_datetime)>get_datetime(draw.drawn_on)]
    origin_type,origin_name=unit.get('origin_reference_doctype'),unit.get('origin_reference_name')
    references=set()
    if origin_type in ('Stock Entry','Purchase Receipt','Delivery Note') and origin_name:
        references.add((origin_type,origin_name))
    elif origin_type=='CFG Process Certificate Run' and origin_name:
        run=frappe.get_doc(origin_type,origin_name)
        if run.get('repack_stock_entry'):
            references.add(('Stock Entry',run.repack_stock_entry))
    for row in [*ledger,*inbound]:
        if get_datetime(row.posting_datetime)>get_datetime(draw.drawn_on):
            delta=row.get('source_qty_delta') if row.get('source_qty_delta') is not None else row.get('destination_qty_delta')
            if flt(delta):
                _fail('The source tag has quantity movements after the original draw; review its genealogy before recovery')
            continue
        if row.get('destination_warehouse')==draw.source_warehouse and row.reference_doctype in ('Stock Entry','Purchase Receipt','Delivery Note'):
            references.add((row.reference_doctype,row.reference_name))
    proofs=[]
    for doctype,name in sorted(references):
        # A historical receipt in another Warehouse is not evidence for this location.
        if not frappe.db.exists('Stock Ledger Entry',{'voucher_type':doctype,'voucher_no':name,
            'item_code':draw.item_code,'warehouse':draw.source_warehouse,'actual_qty':['>',EPS],'is_cancelled':0}):
            continue
        proofs.append(_sle_receipt(doctype,name,draw))
    if not proofs:
        _fail('No exact tag-linked ERP receipt confirms this source Warehouse; reconcile stock and genealogy first')
    return dict(tag=unit.name,visible_code=unit.handling_unit_id,item_code=unit.item_code,
        batch_no=unit.batch_no or '',stock_uom=unit.stock_uom,warehouse=unit.current_warehouse,
        certificate_set=unit.get('process_certificate_set'),proofs=proofs,
        warehouse_history=[dict(row) for row in history],warehouse_movements=movements)


def _facts(order, draws, current=False):
    if not draws:
        _fail('Select the exact already-used, unposted Material Draws')
    if frappe.db.exists('Stock Entry',{'work_order':order.name,'docstatus':['<',2]}):
        _fail('Review or discard existing Work Order stock Drafts / postings before first-source recovery; this action cannot reclassify posted consumption')
    scopes={}
    tags={}
    quantities={}
    for draw in draws:
        if draw.material_trace or draw.get('material_trace_line') or draw.status not in ('Used','Carry Forward','Partially Used'):
            _fail('Recover only exact unposted draws without a Material Trace')
        if flt(draw.remaining_qty)>EPS or flt(draw.used_qty)<=EPS or not math.isfinite(flt(draw.used_qty)):
            _fail('Release unused quantities through controlled Material Run recovery before source recovery')
        if not draw.drawn_on:
            _fail('Original Material Draw timestamp is required to verify source warehouse history')
        scope=_scope(order,draw,completed=True,current=current)
        if scope['source_warehouse']==draw.source_warehouse:
            _fail('The selected draw already agrees with ERP; use normal Material Run settlement')
        scopes[draw.name]=scope
        tags[draw.name]=_tag_evidence(draw,current=current)
        key=(draw.item_code,draw.source_warehouse,draw.stock_uom,draw.batch_no or '',tags[draw.name]['certificate_set'] or '')
        quantities[key]=quantities.get(key,0)+flt(draw.used_qty)
    from cfg_kanban.services.dispatch_stock_bridge import _quantity_reader
    from cfg_kanban.services.stock_tag_reconciliation import _dimension, _erp_quantities
    dimension=_dimension()
    balances=[]
    for key,qty in quantities.items():
        item,warehouse,uom,batch,certificate=key
        source=next(d for d in draws if d.item_code==item and d.source_warehouse==warehouse
                    and d.stock_uom==uom and (d.batch_no or '')==batch
                    and (tags[d.name]['certificate_set'] or '')==certificate)
        unit=frappe.get_doc('CFG Kanban Handling Unit',source.source_handling_unit)
        # Reuse the existing exact-source ERP quantity adapter after native/mirror
        # Item, Warehouse and tag Read checks. No generic stock endpoint is elevated.
        reader=_quantity_reader(order.company,warehouse,item,uom,batch,unit)
        available=flt(reader(unit,warehouse))
        if dimension:
            eligible=_erp_quantities((order.company,warehouse,item,batch),dimension).get(certificate,0)
            available=min(available,flt(eligible))
        if available+EPS<qty:
            _fail(f'Insufficient verified ERP source stock for {item} / {batch or "No Batch"} in {warehouse}: used {qty}, available {available}')
        balances.append(dict(item_code=item,warehouse=warehouse,stock_uom=uom,batch_no=batch,certificate_set=certificate,qty=qty,available_qty=available))
    # Reservations are aggregate: several draws on the same original tag must fit once.
    for unit_name in {d.source_handling_unit for d in draws}:
        unit=frappe.get_doc('CFG Kanban Handling Unit',unit_name)
        used=sum(flt(d.used_qty) for d in draws if d.source_handling_unit==unit_name)
        proofs={p['name']:p for d in draws if d.source_handling_unit==unit_name for p in tags[d.name]['proofs']}
        if used>sum(p['qty'] for p in proofs.values())+EPS:
            _fail('Exact tag-linked receipts do not cover the selected used quantity; reconcile source genealogy first')
        outstanding=frappe.get_all(DRAW,filters={'source_handling_unit':unit_name,
            'status':['in',['Open','Partially Used','Carry Forward','Used']]},
            fields=['used_qty','remaining_qty','material_trace'],limit_page_length=0)
        reserved=sum(flt(r.remaining_qty)+(0 if r.material_trace else flt(r.used_qty)) for r in outstanding)
        if flt(unit.available_qty)+EPS<reserved:
            _fail('The source tag cannot cover all outstanding draw reservations; reconcile genealogy first')
    return dict(work_order=order.name,company=order.company,draws=[_identity(d) for d in draws],
                components=scopes,tags=tags,balances=balances)


@frappe.whitelist(methods=['POST'])
def review(cycle_name, draw_names, operator_session_token):
    order,cycle=_order_cycle(cycle_name)
    draws=_draws(order,frappe.parse_json(draw_names) if isinstance(draw_names,str) else draw_names)
    _profile,_session,mode=_authorize(order,cycle,draws,operator_session_token)
    facts=_facts(order,draws)
    return dict(facts=facts,review_hash=fingerprint(facts),permission_mode=mode)


@frappe.whitelist(methods=['POST'])
def get_context(cycle_name, operator_session_token):
    order,cycle=_order_cycle(cycle_name)
    draws=_draws(order)
    _authorize(order,cycle,draws,operator_session_token)
    groups={}
    for draw in draws:
        if draw.material_trace or (frappe.db.table_exists(DOCTYPE) and frappe.db.exists(DOCTYPE,{'material_draw':draw.name})):
            continue
        scope=_scope(order,draw)
        if scope['source_warehouse']==draw.source_warehouse:
            continue
        key=(draw.job_card,draw.item_code,draw.source_warehouse,scope['source_warehouse'])
        row=groups.setdefault(key,dict(job_card=draw.job_card,item_code=draw.item_code,source_warehouse=draw.source_warehouse,
            erp_source_warehouse=scope['source_warehouse'],qty=0,stock_uom=draw.stock_uom,draws=[]))
        row['qty']+=flt(draw.used_qty)
        row['draws'].append(draw.name)
    return dict(work_order=order.name,cycle=cycle.name,groups=list(groups.values()))


@frappe.whitelist(methods=['POST'])
def approve(cycle_name, draw_names, review_hash, reason, event_token, operator_session_token):
    names=frappe.parse_json(draw_names) if isinstance(draw_names,str) else draw_names
    order,cycle=_order_cycle(cycle_name)
    draws=_draws(order,names)
    # Match normal floor lock order: execution / Cycle, Work Order / Job, source tags, draws.
    from cfg_kanban.services.operation_hoppers import lock_execution
    for name in sorted({d.process_execution for d in draws}):
        lock_execution(name,allow_closed=True)
    order=frappe.get_doc('Work Order',order.name,for_update=True)
    if order.docstatus!=1 or not order.skip_transfer or order.get('cfg_kanban_cycle')!=cycle.name:
        _fail('Work Order release or ownership changed; refresh the source recovery')
    # SQL rows have no doctype; rebuild child Documents before permission checks.
    order.set('required_items',frappe.db.sql(
        'select * from `tabWork Order Item` where parent=%s order by name for update',
        order.name,as_dict=True))
    for name in sorted({d.job_card for d in draws}):
        frappe.get_doc('Job Card',name,for_update=True)
    for name in sorted({d.source_handling_unit for d in draws}):
        frappe.get_doc('CFG Kanban Handling Unit',name,for_update=True)
    for name in sorted(names):
        frappe.get_doc(DRAW,name,for_update=True)
    draws=_draws(order,names,current=True)
    profile,session,mode=_authorize(order,cycle,draws,operator_session_token,write=True)
    reason=str(reason or '').strip()
    if len(reason)<10 or len(reason)>2000 or not isinstance(event_token,str) or not 16<=len(event_token)<=128:
        _fail('A detailed reason (10–2,000 characters) and stable request token are required')
    request=dict(cycle=cycle.name,draw_names=sorted(names),reason=reason,review_hash=review_hash)
    key=canonical_key('material-source-recovery',session.name,event_token)
    existing=frappe.db.sql('select payload_json from `tabCFG Kanban Event` where idempotency_key=%s for update',key,as_dict=True)
    if existing:
        old=frappe.parse_json(existing[0].payload_json)
        if old['request']!=request:
            _fail('Retry must keep the exact reviewed draw list, reason and evidence')
        return dict(old['result'],duplicate=True)
    facts=_facts(order,draws,current=True)
    if fingerprint(facts)!=review_hash:
        _fail('Source evidence changed after review; review the exact draws again')
    approvals=[]
    marker=CREATE.set(True)
    try:
        for draw in draws:
            if frappe.db.exists(DOCTYPE,{'material_draw':draw.name}):
                _fail('This draw already has a source recovery approval; use its original settlement')
            doc=frappe.get_doc(dict(doctype=DOCTYPE,material_draw=draw.name,work_order=order.name,
                job_card=draw.job_card,company=order.company,item_code=draw.item_code,batch_no=draw.batch_no,
                stock_uom=draw.stock_uom,used_qty=draw.used_qty,original_erp_source=facts['components'][draw.name]['source_warehouse'],
                approved_source=draw.source_warehouse,reason=reason,approved_by=profile.employee,
                operator_session=session.name,terminal_user=session.terminal_user,approved_on=now_datetime(),
                snapshot_json=frappe.as_json(dict(draw=_identity(draw),scope=facts['components'][draw.name],tag=facts['tags'][draw.name])),
                review_hash=review_hash)).insert(ignore_permissions=True)
            approvals.append(doc.name)
    finally:
        CREATE.reset(marker)
    result=dict(approvals=approvals,work_order=order.name,draws=sorted(names),qty=sum(flt(d.used_qty) for d in draws),
        message='Exact source recovery approved. No ERP stock was posted. Use Settle Material Runs, review its Draft trace, then submit through normal ERP permission checks.')
    record('Material Source Recovery Approved',cycle=cycle.name,work_order=order.name,
        reference_doctype='Work Order',reference_name=order.name,operator=profile.employee,
        operator_session=session.name,terminal_user=session.terminal_user,notes=reason,
        payload=dict(request=request,result=result,permission_mode=mode),idempotency_key=key)
    return result


def approval_for(draw, order, scope=None):
    """Validate an exception against immutable original use and live native receipt evidence."""
    if draw.source_warehouse==(scope or _scope(order,draw))['source_warehouse']:
        return None
    name=frappe.db.get_value(DOCTYPE,{'material_draw':draw.name},'name') if frappe.db.table_exists(DOCTYPE) else None
    if not name:
        _fail(f'Component {draw.item_code} / {draw.operation}: released ERP source is {(scope or _scope(order,draw))["source_warehouse"]}; original draw {draw.name} used {draw.source_warehouse}. Supervisor source recovery is required before settlement.')
    doc=frappe.get_doc(DOCTYPE,name)
    saved=frappe.parse_json(doc.snapshot_json)
    scope=scope or _scope(order,draw)
    if (saved['draw']!=_identity(draw) or saved['scope']!=scope or doc.work_order!=order.name
            or doc.approved_source!=draw.source_warehouse or doc.original_erp_source!=scope['source_warehouse']
            or doc.company!=order.company or abs(flt(doc.used_qty)-flt(draw.used_qty))>EPS):
        _fail('Material source recovery no longer matches the exact released component and original draw')
    # The same original receipt must remain submitted; never substitute another receipt.
    for proof in saved['tag']['proofs']:
        live=_sle_receipt(proof['doctype'],proof['name'],draw)
        if live!=proof:
            _fail('Approved source receipt evidence changed; reconcile it before posting')
    for movement in saved['tag'].get('warehouse_movements') or []:
        if _movement_proof(draw,frappe._dict(movement))!=movement:
            _fail('Approved source warehouse correction changed; reconcile it before posting')
    return doc


def canonical_draw_key(draw, order, execution=None):
    scope=component_scope(order,draw.item_code,draw.operation,
        frappe.get_doc('Job Card',draw.job_card) if order.transfer_material_against=='Job Card' else None)
    approval_for(draw,order,scope)
    return (draw.item_code,scope['source_warehouse'],draw.stock_uom)


def validate_settlement_draws(order, draws):
    for draw in draws:
        execution=frappe.get_doc('CFG Kanban Process Execution',draw.process_execution)
        rules=frappe.parse_json(execution.material_run_rules_json or '[]') or []
        matches=[r for r in rules if r.get('rule_row')==draw.material_flow_rule_row
                 and r.get('item_code')==draw.item_code and r.get('operation')==draw.operation
                 and r.get('scan_warehouse')==draw.source_warehouse and r.get('stock_uom')==draw.stock_uom]
        if len(matches)!=1 or execution.job_card!=draw.job_card or execution.operation!=draw.operation:
            _fail('Original Material Draw no longer matches its exact immutable execution rule')
        canonical_draw_key(draw,order)


def remap_approved_inputs(entry, order, draws):
    """Split an exact native component template only for its approved actual sources."""
    grouped={}
    for draw in draws:
        key=canonical_draw_key(draw,order)
        quantities=grouped.setdefault(key,{})
        quantities[draw.source_warehouse]=quantities.get(draw.source_warehouse,0)+flt(draw.used_qty)
    for key,quantities in grouped.items():
        if set(quantities)=={key[1]}:
            continue
        templates=[row for row in entry.items if row.s_warehouse==key[1]
                   and row.item_code==key[0] and row.stock_uom==key[2] and not row.t_warehouse]
        if not templates:
            _fail('Native ERP mapper has no original component template for this exact approved source recovery')
        values=templates[0].as_dict()
        for row in templates:
            entry.remove(row)
        for warehouse,quantity in sorted(quantities.items()):
            conversion=flt(values.get('conversion_factor') or 1)
            row=dict(values)
            for name in ('name','parent','parenttype','parentfield','idx','docstatus','serial_and_batch_bundle'):
                row.pop(name,None)
            row.update(s_warehouse=warehouse,qty=quantity/conversion,transfer_qty=quantity,batch_no=None)
            entry.append('items',row)


def validate_recovered_entry(entry):
    """Repeat the approval and original receipt gate at native submit, including direct API."""
    if not entry.get('work_order') or entry.get('purpose') not in ('Material Consumption for Manufacture','Manufacture'):
        return
    trace=frappe.db.get_value('CFG Kanban Material Trace',{'stock_entry':entry.name},'name')
    if not trace:
        return
    order=frappe.get_doc('Work Order',entry.work_order)
    if not order.skip_transfer:
        return
    draws=frappe.get_all(DRAW,filters={'material_trace':trace},fields=['*'],limit_page_length=0)
    validate_settlement_draws(order,draws)
