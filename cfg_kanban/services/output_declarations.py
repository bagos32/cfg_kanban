"""Pre-receipt final-output bundling. Declarations reserve identities, never ERP stock."""
import math
import frappe
from frappe.utils import cint, flt, now_datetime
from cfg_kanban.services.events import record
from cfg_kanban.services.idempotency import canonical_key
from cfg_kanban.services.operator_auth import require_operator
from cfg_kanban.services.logistics_foundation import resolve_logistics_scan
from cfg_kanban.services.physical_identity import normalize_physical_code

DT='CFG Kanban Output Declaration'
EPS=0.000001
ACTIVE=('Declared','Bound to Draft')


def installed():return frappe.db.table_exists(DT)


def _bundle_schema():
    if not frappe.get_meta(DT).has_field('bundle_increments_json'):
        frappe.throw('Migrate CFG Kanban, clear cache and restart before using grouped output bundles')


def _supervisor(profile):
    if profile.kanban_role not in ('Supervisor','Development Proxy') or profile.allowed_operations or profile.allowed_workstations:
        frappe.throw('An unrestricted Supervisor must prepare/post station-declared output')


def _station(token, session_token, action=None):
    from cfg_kanban.api.operator import _resolve_card_name
    name=_resolve_card_name(token)
    card=frappe.get_doc('CFG Kanban Card',name) if name else None
    if not card or card.card_type!='Workstation Queue Card' or not card.active or card.blocked or not card.current_station or not card.queue_company:
        frappe.throw('Scan an active Workstation Queue Card with Company and Workstation configured')
    profile,session=require_operator(session_token,action,workstation=card.current_station)
    return card,profile,session


def _order(name, lock=False):
    locked=frappe.db.sql('select * from `tabWork Order` where name=%s for update',name,as_dict=True) if lock else None
    order=frappe.get_doc('Work Order',name)
    if locked:order.update(locked[0])
    cycle=frappe.get_doc('CFG Kanban Cycle',order.cfg_kanban_cycle) if order.get('cfg_kanban_cycle') else None
    if not cycle:frappe.throw('Only a Kanban-owned Work Order can declare station output')
    master=frappe.get_doc('CFG Kanban Master',cycle.kanban_master)
    return order,cycle,master


def _declarations(work_order, current=False):
    return frappe.db.sql('select * from `tabCFG Kanban Output Declaration` where work_order=%s order by declared_on,name'+
        (' for update' if current else ''),work_order,as_dict=True)


def _output_data_enabled(order):
    saved = frappe.db.get_value('CFG Kanban Cycle', order.cfg_kanban_cycle, 'certificate_bindings_json')
    return any(row.get('target_context') == 'Finished Stock Tag'
        for row in (frappe.parse_json(saved).get('rules', []) if saved else []))


def _final_jobs(order,current=False):
    operations=sorted(order.operations,key=lambda row:(cint(row.get('sequence_id') or row.idx),cint(row.idx)))
    if not operations:frappe.throw('Work Order has no final ERP operation')
    final=operations[-1]
    fields=['name','operation','workstation','total_completed_qty','docstatus','status']
    has_id=frappe.get_meta('Job Card').has_field('operation_id')
    if has_id:fields.append('operation_id')
    jobs=frappe.db.sql('select '+','.join(fields)+' from `tabJob Card` where work_order=%s and operation=%s and docstatus<2 order by name'+(' for update' if current else ''),(order.name,final.operation),as_dict=True)
    repeated=sum(1 for row in operations if row.operation==final.operation)>1
    result=[]
    for job in jobs:
        if job.get('operation_id'):
            if job.operation_id!=final.name:continue
        elif repeated:
            frappe.throw('Repeated final operation requires exact Job Card operation-row identity; reconcile this route')
        result.append(job)
    return final.operation,result


def availability(order, master, workstation, current=False):
    operation,jobs=_final_jobs(order,current)
    total=sum(max(0,flt(job.total_completed_qty)) for job in jobs)
    dedicated=master.get('output_packing_workstation')
    local=total if dedicated==workstation else (0 if dedicated else sum(max(0,flt(job.total_completed_qty)) for job in jobs if job.workstation==workstation))
    declarations=_declarations(order.name,current)
    data_enabled = _output_data_enabled(order)
    pending=sum(flt(row.qty) for row in declarations if row.status in ACTIVE)
    posted=sum(flt(row.qty) for row in declarations if row.status=='Posted')
    local_taken=sum(flt(row.qty) for row in declarations if row.workstation==workstation and row.status in (*ACTIVE,'Posted'))
    unlocated_posted=max(0,flt(order.produced_qty)-posted)
    available=max(0,min(total-flt(order.produced_qty)-pending,local-local_taken-unlocated_posted,flt(order.qty)-flt(order.produced_qty)-pending))
    return {'operation':operation,'reported_good_qty':total,'station_good_qty':local,'already_received_qty':flt(order.produced_qty),
        'pending_declared_qty':pending,'available_qty':available,'declarations':[dict(row) for row in declarations],
        'job_cards':[dict(job) for job in jobs],
        'handoff_enabled':bool(cint(master.get('enable_certification_output_handoff'))),
        'output_data_enabled':data_enabled,
        'batch_controlled':bool(frappe.db.get_value('Item',order.production_item,'has_batch_no')),
        'progress_choices':_handoff_choices(order,master,jobs if dedicated==workstation else [j for j in jobs if j.workstation==workstation],declarations) if data_enabled or cint(master.get('enable_certification_output_handoff')) else []}


def _validate_order(order,cycle,master,card):
    if order.docstatus!=1 or order.status in ('Completed','Closed','Stopped','Cancelled') or cycle.status in ('Completed','Cancelled'):
        frappe.throw('Use an active submitted Work Order with an open Production Cycle')
    if master.control_type!='Production' or not cint(master.get('enable_station_output_declarations')):
        frappe.throw('Enable station output declarations on this Production Master first')
    if order.company!=card.queue_company:frappe.throw('Work Order and station belong to different Companies')
    if master.company!=order.company or master.item_code!=order.production_item:
        frappe.throw('The Master Item/Company changed after Work Order release; reconcile its packing setup')
    if master.stock_uom!=frappe.db.get_value('Item',order.production_item,'stock_uom'):
        frappe.throw('The Master stock UOM differs from the finished Item; reconcile before declaring output')
    from cfg_kanban.services.production_cancellation import assert_cycle_not_under_cancellation
    assert_cycle_not_under_cancellation(cycle.name)
    if frappe.db.sql("select name from `tabStock Entry` where work_order=%s and purpose='Manufacture' and docstatus=0 for update",order.name):
        frappe.throw('A Manufacture Draft already exists. Review/post/discard it before declaring another bundle')


@frappe.whitelist()
def station_output_context(station_scan,operator_session_token=None):
    if not installed():frappe.throw('Run the migration to install station output declarations')
    _bundle_schema()
    card,profile,_session=_station(station_scan,operator_session_token)
    # Candidate discovery is bounded by Company, open Work Orders and configured Masters.
    orders=[row.name for row in frappe.db.sql("""select distinct wo.name
        from `tabWork Order` wo
        join `tabCFG Kanban Cycle` cycle on cycle.name=wo.cfg_kanban_cycle
        join `tabCFG Kanban Master` master on master.name=cycle.kanban_master
        where wo.company=%s and wo.docstatus=1 and wo.status not in ('Completed','Closed','Stopped','Cancelled')
          and cycle.status not in ('Completed','Cancelled') and master.control_type='Production'
          and master.enable_station_output_declarations=1
          and (master.output_packing_workstation=%s
            or (ifnull(master.output_packing_workstation,'')='' and exists
                (select 1 from `tabJob Card` job where job.work_order=wo.name and job.workstation=%s and job.docstatus<2))
            or exists (select 1 from `tabCFG Kanban Output Declaration` declaration
                where declaration.work_order=wo.name and declaration.workstation=%s and declaration.status in ('Declared','Bound to Draft')))
        order by wo.name""",(card.queue_company,card.current_station,card.current_station,card.current_station),as_dict=True)]
    choices=[]
    for name in orders:
        order,cycle,master=_order(name)
        if not cint(master.get('enable_station_output_declarations')) or cycle.status in ('Completed','Cancelled') or not order.operations:continue
        info=availability(order,master,card.current_station)
        if info.get('output_data_enabled'):
            from cfg_kanban.services.adhoc_tasks import company_allowed
            if not company_allowed(profile,order.company):continue
        if profile.allowed_operations and info['operation'] not in {row.operation for row in profile.allowed_operations}:continue
        if info['station_good_qty']<=EPS and not any(row['workstation']==card.current_station and row['status'] in ACTIVE for row in info['declarations']):continue
        choices.append({'work_order':name,'cycle':cycle.name,'item_code':order.production_item,'stock_uom':master.stock_uom,
            'warehouse':master.destination_warehouse or order.fg_warehouse,**info})
    return {'station_card':card.name,'station_scan':card.card_number,'workstation':card.current_station,'company':card.queue_company,'choices':choices}


def canonical_output_code(code):
    identity=resolve_logistics_scan(code)
    if identity and identity.get('visible_code'):return identity['visible_code']
    if identity and identity.get('identity_type')=='Handling Unit':
        return frappe.db.get_value('CFG Kanban Handling Unit',identity['name'],'handling_unit_id')
    return code


def identity_key(code):return canonical_key('pending-output-identity',canonical_output_code(code)) if code else None


def lock_identity(code):
    """Share exact physical identity locks with ordinary staging and tag activation."""
    identity=resolve_logistics_scan(code)
    if identity and identity.get('identity_type')=='Handling Unit':
        frappe.db.sql('select name from `tabCFG Kanban Handling Unit` where name=%s for update',identity['name'])
    else:
        if identity and identity.get('identity_type')=='Tag Range Candidate':
            from cfg_kanban.services.tag_registry import materialize_tag_family_for_code
            materialize_tag_family_for_code(code)
        rows=frappe.db.sql('select name from `tabCFG Kanban Tag Identity` where visible_code=%s for update',code)
        if not rows:frappe.throw('Scan a registered unused main tag or Production Output Container')
    return identity


def reservation(code,stock_entry=None,declaration=None,activation=False,production_topup=None):
    if not installed() or not code:return None
    code=canonical_output_code(code)
    identity=lock_identity(code)
    if frappe.db.table_exists("CFG Certificate Output"):
        from cfg_kanban.services.certificate_inputs import assert_output_available
        assert_output_available(code)
    if frappe.db.table_exists('CFG Kanban Production Output Claim'):
        from cfg_kanban.services.production_output_topups import assert_identity_available
        assert_identity_available(code, stock_entry=stock_entry, claim_name=production_topup)
    container=identity['name'] if identity and identity.get('identity_type')=='Handling Unit' else None
    native=frappe.db.sql("""select trace.stock_entry from `tabCFG Kanban Material Trace Line` line
        join `tabCFG Kanban Material Trace` trace on trace.name=line.parent
        where trace.status='Draft' and line.direction='Output' and line.status='Pending'
          and (line.pending_tag_code=%s or line.physical_container=%s) for update""",(code,container),as_dict=True)
    if any(row.stock_entry!=stock_entry for row in native):
        frappe.throw('This output identity is already staged on another native Draft')
    rows=frappe.db.sql('select name,status,stock_entry from `tabCFG Kanban Output Declaration` where active_tag_key=%s or active_container_key=%s for update',
        (identity_key(code),identity_key(code)),as_dict=True)
    if not rows:return None
    row=rows[0]
    if row.name==declaration:return row
    if stock_entry and row.status=='Bound to Draft' and row.stock_entry==stock_entry:
        if activation and frappe.db.get_value('Stock Entry',stock_entry,'docstatus')!=1:
            frappe.throw('Pending declared output activates only inside submitted ERP receipt reconciliation')
        return row
    frappe.throw('This tag/bin is reserved by pending output declaration '+row.name)


def _identity(tag_code,container_code,company,warehouse,declaration=None,stock_entry=None):
    from cfg_kanban.services.production_trace import _validate_unused_main_tag,_production_output_container
    for code in sorted(filter(None,[tag_code,container_code])):reservation(code,stock_entry,declaration)
    if tag_code:_validate_unused_main_tag(tag_code)
    container=_production_output_container(container_code,company,warehouse,stock_entry=stock_entry,declaration=declaration) if container_code else None
    if container:
        from cfg_kanban.services.operation_hoppers import assert_no_operation_fill
        assert_no_operation_fill(container.name,'declaring finished output')
    return container


@frappe.whitelist()
def declare_output(station_scan,work_order,qty,event_token,tag_code=None,container_code=None,notes=None,operator_session_token=None,source_progress=None,planned_batch=None,sources=None):
    if not installed():frappe.throw('Run the migration to install station output declarations')
    _bundle_schema()
    card,profile,session=_station(station_scan,operator_session_token,'report_progress')
    order,cycle,master=_order(work_order,lock=True)
    try:qty=float(qty)
    except (TypeError,ValueError):frappe.throw('Enter a finite positive bundle quantity')
    if not math.isfinite(qty) or qty<=EPS or not event_token:frappe.throw('A finite positive quantity and stable action token are required')
    tag_code=canonical_output_code(normalize_physical_code(tag_code)) if tag_code else None
    container_code=canonical_output_code(normalize_physical_code(container_code)) if container_code else None
    if not tag_code and not container_code:frappe.throw('Scan a preprinted output tag, a permanent bin, or both')
    key=canonical_key('station-output-declaration',event_token)
    fingerprint=canonical_key('station-output-request',card.name,work_order,qty,tag_code,container_code,str(notes or '').strip())
    if source_progress or planned_batch:
        fingerprint=canonical_key('station-output-handoff',fingerprint,source_progress or '',planned_batch or '')
    sources = frappe.parse_json(sources) if isinstance(sources,str) else sources
    if sources is not None:
        fingerprint=canonical_key('station-output-tranches',fingerprint,sources)
    action_key=canonical_key('station-output-bundle-action',event_token)
    existing=frappe.db.sql('select * from `tabCFG Kanban Output Declaration` where idempotency_key=%s for update',key,as_dict=True)
    if existing:
        if existing[0].request_fingerprint!=fingerprint:frappe.throw('This retry token was used for different output declaration data')
        if existing[0].get('output_certificate_data_json'):
            from cfg_kanban.services.adhoc_tasks import company_allowed
            if not company_allowed(profile, existing[0].company):
                frappe.throw('Company is outside this operator scope', frappe.PermissionError)
        return _bundle_result(existing[0],key,duplicate=True)
    audit=frappe.db.get_value('CFG Kanban Event',{'idempotency_key':action_key},'payload_json')
    if audit:
        value=frappe.parse_json(audit)
        if value.get('request_fingerprint')!=fingerprint:frappe.throw('This retry token belongs to different bundle data')
        row=frappe.get_doc(DT,value['declaration'])
        if row.work_order!=order.name or row.company!=card.queue_company:frappe.throw('Bundle retry is outside this station Company')
        if row.get('output_certificate_data_json'):
            from cfg_kanban.services.adhoc_tasks import company_allowed
            if not company_allowed(profile,order.company):frappe.throw('Company is outside this operator scope',frappe.PermissionError)
        require_operator(operator_session_token,'report_progress',operation=value['operation'],workstation=card.current_station)
        return dict(name=row.name,qty=value['added_qty'],bundle_qty=row.qty,status=row.status,duplicate=True)
    _validate_order(order,cycle,master,card)
    info=availability(order,master,card.current_station,current=True)
    require_operator(operator_session_token,'report_progress',operation=info['operation'],workstation=card.current_station)
    if qty>info['available_qty']+EPS:frappe.throw('Bundle quantity exceeds reported good output still available at this station: '+str(info['available_qty']))
    # An active tag can hold several immutable declarations under one physical claim.
    identity=resolve_logistics_scan(tag_code) if tag_code else None
    topup=None
    existing_tag=bool(identity and identity.get('identity_type')=='Handling Unit' and frappe.db.get_value('CFG Kanban Handling Unit',identity['name'],'tag_kind')!='Reusable Container')
    container_preview=None
    if container_code and frappe.db.table_exists('CFG Kanban Production Output Claim'):
        from cfg_kanban.services.production_output_topups import preview
        container_preview=preview(order,master,container_code)
    selected=_bundle_sources(order,master,info,qty,source_progress,planned_batch,sources,
        allow_topup_batch=existing_tag or bool(container_preview))
    output_data = _bundle_data(order,cycle,info,selected,profile)
    if frappe.db.get_value('UOM',master.stock_uom,'must_be_whole_number') and abs(qty-round(qty))>EPS:frappe.throw('This stock UOM requires whole quantities')
    if frappe.db.get_value('Item',order.production_item,'has_serial_no'):frappe.throw('ERP serial-controlled output requires exact native serial staging; use the Draft trace workflow')
    from cfg_kanban.services.trace_policy import effective_trace_policy,NO_TAG
    policy=effective_trace_policy(order.production_item,order.company)
    if policy.production_output_tag_policy==NO_TAG or not policy.allow_partial_tag_quantity:
        frappe.throw('Enable production-output tags and Allow ERP Quantity Across Multiple Tags for station bundling')
    pending=_pending_bundle(tag_code,container_code)
    step=dict(action_key=key,request_fingerprint=fingerprint,qty=qty,sources=selected,
        operator=profile.employee,operator_session=session.name,terminal_user=session.terminal_user,
        workstation=card.current_station,declared_on=str(now_datetime()))
    if pending:
        return _append_bundle(pending,order,cycle,master,card,profile,session,info,step,planned_batch,tag_code,container_code,notes,action_key)
    if container_preview:
        if tag_code and container_preview.get('stock_code')!=tag_code:
            frappe.throw('Scan the existing bin alone or its exact loaded Stock Tag; do not replace its contents')
        from cfg_kanban.services.production_output_topups import claim_output
        topup=claim_output(order,master,container_code,planned_batch,**({'output_data':output_data} if output_data else {}))
    if existing_tag and not topup:
        if container_code:frappe.throw('Top up the existing main tag in place; do not select a new output bin')
        from cfg_kanban.services.production_output_topups import claim_output
        topup=claim_output(order,master,tag_code,planned_batch,**({'output_data':output_data} if output_data else {}))
    warehouse=master.destination_warehouse or order.fg_warehouse
    container=(_identity(tag_code,container_code,order.company,warehouse) if not topup else
        frappe.get_doc('CFG Kanban Handling Unit',topup.physical_container) if topup.get('physical_container') else None)
    declaration=frappe.get_doc({'doctype':DT,'status':'Declared','work_order':order.name,'kanban_cycle':cycle.name,'kanban_master':master.name,
        'station_card':card.name,'workstation':card.current_station,'company':order.company,'item_code':order.production_item,'stock_uom':master.stock_uom,
        'source_progress':selected[0].get('source_progress'),'planned_batch':planned_batch,
        'bundle_increments_json':frappe.as_json(dict(version=1,increments=[step])),
        'output_certificate_data_json':frappe.as_json(output_data) if output_data else None,
        'warehouse':warehouse,'qty':qty,'tag_code':tag_code,'container_code':container_code,'physical_container':container.name if container else None,
        'handling_unit_type':'Container','declared_on':now_datetime(),'operator':profile.employee,'operator_session':session.name,'terminal_user':session.terminal_user,
        'notes':str(notes or '').strip(),'source_snapshot':frappe.as_json(dict({key:info[key] for key in ('operation','reported_good_qty','station_good_qty','available_qty','already_received_qty','job_cards')},master_revision=master.get('revision'))),'previous_container_state':container.movement_state if container else None,
        'idempotency_key':key,'request_fingerprint':fingerprint,'active_tag_key':identity_key(tag_code) if not topup else None,'active_container_key':identity_key(container_code),'production_output_claim':topup.name if topup else None})
    declaration.flags.controlled_output_declaration=True
    declaration.insert(ignore_permissions=True)
    if container and not topup:container.db_set('movement_state','Reserved',update_modified=False)
    _bundle_audit(declaration,step,info,profile,session,action_key)
    return dict(name=declaration.name,qty=qty,bundle_qty=declaration.qty,status=declaration.status,duplicate=False)


def receipt_plan(order, master, qty, profile):
    if not installed():return []
    rows=[row for row in _declarations(order.name,True) if row.status=='Declared']
    enabled=cint(master.get('enable_station_output_declarations')) or bool(rows)
    if not enabled:return []
    _supervisor(profile)
    if not rows or abs(sum(flt(row.qty) for row in rows)-flt(qty))>EPS:
        frappe.throw('Receipt quantity must equal all pending declared bundles: '+str(sum(flt(row.qty) for row in rows)))
    return rows


def adopt(entry_name,declarations,token,card):
    if not declarations:return 0
    from cfg_kanban.services.production_trace import stage_output_tag,_get_trace
    profile,session=require_operator(token,'production_receipt')
    _supervisor(profile)
    entry=frappe.get_doc('Stock Entry',entry_name)
    outputs=[row for row in entry.items if row.item_code==declarations[0].item_code and row.t_warehouse and not row.s_warehouse]
    if len(outputs)!=1:frappe.throw('Station declarations require one unambiguous finished output row')
    output=outputs[0]
    if abs(flt(output.transfer_qty or output.qty)-sum(flt(row.qty) for row in declarations))>EPS:frappe.throw('Draft output differs from declared bundle total')
    for row in declarations:
        if row.warehouse!=output.t_warehouse or row.stock_uom!=output.stock_uom:frappe.throw('Declared warehouse/UOM differs from the Manufacture output')
        frappe.db.set_value(DT,row.name,{'status':'Bound to Draft','stock_entry':entry.name})
        if row.get('production_output_claim'):
            from cfg_kanban.services.production_output_topups import bind_declaration
            bind_declaration(row,entry)
        extra={'output_declaration':row.name} if row.get('production_output_claim') else {}
        stage_output_tag(entry.name,output.name,row.tag_code or row.container_code,row.qty,operator_session_token=token,kanban_card=card,**extra)
        trace=_get_trace(entry.name)
        line=next(line for line in trace.lines if line.status=='Pending' and (line.get('output_declaration')==row.name if row.get('production_output_claim') else line.pending_tag_code==(row.tag_code or row.container_code)))
        line.output_declaration = row.name
        trace.save(ignore_permissions=True)
        if row.tag_code and row.physical_container and not row.get('production_output_claim'):
            _identity(None,row.container_code,row.company,row.warehouse,stock_entry=entry.name)
            line.physical_container=row.physical_container;trace.save(ignore_permissions=True)
        frappe.db.set_value(DT,row.name,'material_trace_line',line.name)
        record('Output Declaration Bound to Draft',cycle=row.kanban_cycle,reference_doctype=DT,reference_name=row.name,qty=row.qty,
            operator=profile.employee,operator_session=session.name,terminal_user=session.terminal_user,
            payload={'stock_entry':entry.name,'trace_line':line.name},idempotency_key=canonical_key('output-declaration-bound',row.name,entry.name))
    return len(declarations)


def authorize_posting(entry,profile,session):
    if installed() and entry.purpose=='Manufacture' and frappe.db.exists(DT,{'stock_entry':entry.name,'status':'Bound to Draft'}):
        _supervisor(profile)
        frappe.local.station_output_posting_actor={'entry':entry.name,'operator':profile.employee,'operator_session':session.name}


def validate_receipt(doc,method=None):
    if not installed() or doc.get('purpose')!='Manufacture' or not doc.get('work_order'):return
    if not frappe.db.get_value('Work Order',doc.work_order,'cfg_kanban_cycle'):return
    order,cycle,master=_order(doc.work_order,lock=True)
    rows=[row for row in _declarations(doc.work_order,True) if row.status in ACTIVE]
    if not rows:return
    if frappe.db.sql('select name from `tabJob Card` where work_order=%s and docstatus<2 and status!=%s for update',(doc.work_order,'Completed')):
        frappe.throw('Complete all Job Cards before posting station-declared output')
    _operation,jobs=_final_jobs(order,current=True)
    if sum(flt(row.qty) for row in rows)+flt(order.produced_qty)>sum(flt(job.total_completed_qty) for job in jobs)+EPS:
        frappe.throw('Pending declarations exceed the current final-operation good output; reconcile before posting')
    actor=getattr(frappe.local,'station_output_posting_actor',{}) or {}
    if actor.get('entry')!=doc.name and not set(frappe.get_roles())&{'Stock Manager','Manufacturing Manager','System Manager'}:
        frappe.throw('A Supervisor must review and submit station-declared output')
    selected=[row for row in rows if row.stock_entry==doc.name and row.status=='Bound to Draft']
    if not selected:frappe.throw('Adopt pending station declarations into this Manufacture Draft before posting')
    from cfg_kanban.services.production_trace import _get_trace
    trace=_get_trace(doc.name);lines={line.name:line for line in trace.lines} if trace else {}
    output_qty=sum(flt(row.transfer_qty or row.qty) for row in doc.items if row.t_warehouse and not row.s_warehouse and row.item_code==selected[0].item_code)
    if abs(output_qty-sum(flt(row.qty) for row in selected))>EPS:frappe.throw('Receipt quantity must equal its declared bundle total')
    for row in selected:
        line=lines.get(row.material_trace_line)
        if row.get('source_progress'):
            validate_bundle_sources(row,order,jobs=jobs,current=True)
            if (row.get('planned_batch') or '') != ((line.batch_no if line else '') or ''):
                frappe.throw('Manufacture Batch differs from the declared certification source; reconcile before posting')
        if not line or line.status!='Pending' or line.direction!='Output' or abs(flt(line.qty)-flt(row.qty))>EPS or line.pending_tag_code!=(row.tag_code or row.container_code) or (line.physical_container or None)!=(row.physical_container or None):
            frappe.throw('A declared output trace line changed or was cancelled; reconcile declarations before posting')


def confirm_receipt(doc):
    if not installed() or doc.get('purpose')!='Manufacture':return
    from cfg_kanban.services.production_trace import _get_trace
    trace=_get_trace(doc.name);lines={line.name:line for line in trace.lines} if trace else {}
    for row in frappe.get_all(DT,filters={'stock_entry':doc.name,'status':'Bound to Draft'},fields=['name','material_trace_line','qty','kanban_cycle'],limit_page_length=0):
        line=lines.get(row.material_trace_line)
        if not line or line.status!='Confirmed' or not line.handling_unit:frappe.throw('Declared output was not activated by native submission')
        frappe.db.set_value(DT,row.name,{'status':'Posted','handling_unit':line.handling_unit,'active_tag_key':None,'active_container_key':None})
        actor=getattr(frappe.local,'station_output_posting_actor',{}) or {}
        record('Declared Output Posted',cycle=row.kanban_cycle,reference_doctype=DT,reference_name=row.name,qty=row.qty,
            operator=actor.get('operator'),operator_session=actor.get('operator_session'),terminal_user=frappe.session.user,
            payload={'stock_entry':doc.name,'handling_unit':line.handling_unit},idempotency_key=canonical_key('declared-output-posted',row.name,doc.name))


def reverse_receipt(doc):
    if not installed():return
    rows = frappe.get_all(DT,filters={'stock_entry':doc.name,'status':'Posted'},fields=['name','qty','kanban_cycle','output_certificate_data_json'],limit_page_length=0)
    if any(row.get('output_certificate_data_json') for row in rows):
        from cfg_kanban.services.finished_certificate_data import reverse_receipt as reverse_fields
        reverse_fields(doc)
    for row in rows:
        frappe.db.set_value(DT,row.name,{'status':'Voided','active_tag_key':None,'active_container_key':None})
        record('Declared Output Voided',cycle=row.kanban_cycle,reference_doctype=DT,reference_name=row.name,qty=row.qty,
            terminal_user=frappe.session.user,payload={'cancelled_stock_entry':doc.name},idempotency_key=canonical_key('declared-output-voided',row.name,doc.name))


def protect_draft_delete(doc,method=None):
    if installed() and frappe.db.exists(DT,{'stock_entry':doc.name,'status':'Bound to Draft'}):
        frappe.throw('Cancel the bound output declarations with a Supervisor reason before discarding/deleting this Draft')


@frappe.whitelist()
def cancel_declaration(declaration_name,reason,event_token,operator_session_token=None):
    row=frappe.get_doc(DT,declaration_name)
    card_scan=frappe.db.get_value('CFG Kanban Card',row.station_card,'card_number')
    card,profile,session=_station(card_scan,operator_session_token,'report_progress')
    snapshot=frappe.parse_json(row.source_snapshot or '{}')
    require_operator(operator_session_token,'report_progress',operation=snapshot.get('operation'),workstation=row.workstation)
    from cfg_kanban.services.output_bundle_model import increments
    if profile.employee!=row.operator or any(step.get('operator',row.operator)!=profile.employee for step in increments(row)):_supervisor(profile)
    _order(row.work_order,lock=True);row.reload()
    if frappe.db.table_exists("CFG Certificate Input"):
        from cfg_kanban.services.certificate_inputs import protect_declaration
        protect_declaration(row)
    reason=str(reason or '').strip()
    if not reason or not event_token:frappe.throw('A cancellation reason and stable token are required')
    cancel_key=canonical_key('cancel-output-declaration',row.name,event_token)
    cancel_request=canonical_key('cancel-output-request',row.name,reason)
    if row.status=='Cancelled':
        if row.get('cancel_action_key')!=cancel_key or row.get('cancel_request_fingerprint')!=cancel_request:
            frappe.throw('This declaration was already cancelled; retry only its original cancellation data')
        return {'name':row.name,'duplicate':True}
    if row.status=='Bound to Draft':
        _supervisor(profile)
        from cfg_kanban.services.production_trace import cancel_trace_line
        frappe.local.cancelling_output_declaration=row.name
        try:
            cancel_trace_line(row.stock_entry,row.material_trace_line,operator_session_token=operator_session_token,kanban_card=frappe.db.get_value('CFG Kanban Cycle',row.kanban_cycle,'kanban_card'))
        finally:
            frappe.local.cancelling_output_declaration=None
    elif row.status!='Declared':frappe.throw('Posted output must use controlled ERP receipt cancellation')
    for code in sorted(filter(None,[row.tag_code,row.container_code])):reservation(code,row.stock_entry,row.name,production_topup=row.get('production_output_claim'))
    frappe.db.set_value(DT,row.name,{'status':'Cancelled','active_tag_key':None,'active_container_key':None,'cancelled_on':now_datetime(),'cancelled_by':profile.employee,'cancel_action_key':cancel_key,'cancel_request_fingerprint':cancel_request})
    if row.get('production_output_claim'):
        from cfg_kanban.services.production_output_topups import cancel_declaration as cancel_topup
        cancel_topup(row)
    if row.physical_container and not row.get('production_output_claim'):
        if frappe.db.get_value('CFG Kanban Handling Unit',row.physical_container,'movement_state')!='Reserved':
            frappe.throw('The reserved bin state changed; reconcile it before cancelling this declaration')
        frappe.db.set_value('CFG Kanban Handling Unit',row.physical_container,'movement_state',row.previous_container_state or 'Empty')
    record('Output Declaration Cancelled',cycle=row.kanban_cycle,reference_doctype=DT,reference_name=row.name,notes=reason,operator=profile.employee,operator_session=session.name,
        terminal_user=session.terminal_user,idempotency_key=cancel_key)
    return {'name':row.name,'duplicate':False}


@frappe.whitelist()
def classify_output_identity(station_scan,work_order,scan_value,operator_session_token=None):
    _bundle_schema()
    card,_profile,_session=_station(station_scan,operator_session_token,'report_progress')
    order,cycle,master=_order(work_order)
    _validate_order(order,cycle,master,card)
    info=availability(order,master,card.current_station)
    require_operator(operator_session_token,'report_progress',operation=info['operation'],workstation=card.current_station)
    if info['station_good_qty']<=EPS:frappe.throw('No reported final-operation good output belongs to this station')
    code=canonical_output_code(normalize_physical_code(scan_value));identity=resolve_logistics_scan(code)
    pending=_pending_bundle(code,None) or _pending_bundle(None,code)
    if pending:
        _can_append_bundle(pending,order,card)
        return dict(kind='bin' if pending.container_code==code else 'tag',code=code,output_mode='Add Pending',
            pending_declaration=pending.name,qty_before=flt(pending.qty),batch_no=pending.planned_batch,
            tag_code=pending.tag_code,container_code=pending.container_code)
    if identity and identity.get('identity_type')=='Handling Unit':
        from cfg_kanban.services.production_trace import _production_output_container
        unit=frappe.get_doc('CFG Kanban Handling Unit',identity['name'])
        if unit.tag_kind!='Reusable Container':
            from cfg_kanban.services.production_output_topups import preview
            return preview(order,master,code)
        from cfg_kanban.services.production_output_topups import preview
        filled=preview(order,master,code)
        if filled:return filled
        _production_output_container(unit.handling_unit_id,order.company,master.destination_warehouse or order.fg_warehouse)
        return {'kind':'bin','code':unit.handling_unit_id}
    from cfg_kanban.services.production_trace import _validate_unused_main_tag
    _validate_unused_main_tag(code)
    if frappe.db.sql('select name from `tabCFG Kanban Output Declaration` where active_tag_key=%s',identity_key(code)):
        frappe.throw('This output tag is already reserved by a declaration')
    return {'kind':'tag','code':code}


def protect_trace_line_cancel(stock_entry,trace_line):
    if not installed():return
    rows=frappe.db.sql("select name from `tabCFG Kanban Output Declaration` where stock_entry=%s and material_trace_line=%s and status='Bound to Draft' for update",(stock_entry,trace_line))
    if rows and rows[0][0]!=getattr(frappe.local,'cancelling_output_declaration',None):
        frappe.throw('Cancel this output declaration from the station action, with a Supervisor reason; its trace and identity reservations must be released together')


def pending_identity(scan):
    if not installed():return None
    rows=frappe.db.sql("select name,work_order,item_code,stock_uom,qty,workstation,status,tag_code,container_code from `tabCFG Kanban Output Declaration` where active_tag_key=%s or active_container_key=%s",(identity_key(scan),identity_key(scan)),as_dict=True)
    return dict(rows[0]) if rows else None


def _handoff_choices(order,master,jobs,declarations):
    if not jobs:return []
    from cfg_kanban.services.output_bundle_model import used_quantities
    try:used=used_quantities(declarations)
    except ValueError as error:frappe.throw(str(error))
    result=[]
    progress_rows=frappe.get_all('CFG Kanban Operation Progress',
            filters={'linked_job_card':['in',[job.name for job in jobs]],'good_qty':['>',0],'cancelled':0},
            fields=['name','good_qty','material_run','posting_datetime','operator','material_consumption_json'],
            order_by='posting_datetime asc,name asc',limit_page_length=0)
    run_names=[row.material_run for row in progress_rows if row.material_run]
    run_map={row.name:row for row in frappe.get_all('CFG Kanban Operation Material Run',
        filters={'name':['in',run_names or ['__none__']]},fields=['name','status','work_order','progress'],limit_page_length=0)}
    for row in progress_rows:
        if not row.material_run:continue
        run=run_map.get(row.material_run)
        available=flt(row.good_qty)-used.get(row.name,0)
        if available>EPS and run and run.status=='Progress Posted' and run.work_order==order.name and run.progress==row.name:
            extra = {}
            payload = row.get('material_consumption_json')
            if payload:
                from cfg_kanban.services.finished_certificate_data import summary
                extra = summary(payload)
            result.append(dict(name=row.name,available_qty=available,material_run=row.material_run,operator=row.operator,reported_on=row.posting_datetime,**extra))
    return result


def _validate_handoff_declaration(order,master,info,qty,source_progress,planned_batch,allow_topup_batch=False):
    if not cint(master.get('enable_certification_output_handoff')) and not info.get('output_data_enabled'):
        if source_progress or (planned_batch and not allow_topup_batch):frappe.throw('Enable optional certification output handoff on this Production Master first')
        return
    if not source_progress:frappe.throw('Select the exact final Production Progress for this physical bundle')
    selected=next((row for row in info['progress_choices'] if row['name']==source_progress),None)
    if not selected or qty>flt(selected['available_qty'])+EPS:
        frappe.throw('This exact production Progress cannot supply the requested undeclared quantity')
    if info['batch_controlled']:
        if not planned_batch or frappe.db.get_value('Batch',planned_batch,'item')!=order.production_item:
            frappe.throw('Scan the planned ERPNext Batch belonging to this finished Item')
    elif planned_batch:frappe.throw('Do not enter a Batch for a non-Batch-controlled Item')


def _bundle_result(row,action_key,duplicate=False):
    from cfg_kanban.services.output_bundle_model import increments
    try:steps=increments(row)
    except ValueError as error:frappe.throw(str(error))
    step=next((s for s in steps if s.get('action_key')==action_key),None)
    return dict(name=row.name,qty=step['qty'] if step else row.qty,bundle_qty=row.qty,status=row.status,duplicate=duplicate)


def bundle_allocations(row):
    from cfg_kanban.services.output_bundle_model import allocations
    try:return allocations(row)
    except (ValueError,TypeError) as error:frappe.throw(str(error))


def _bundle_sources(order,master,info,qty,source_progress,planned_batch,sources=None,allow_topup_batch=False):
    from cfg_kanban.services.output_bundle_model import validate_sources
    uses=bool(cint(master.get('enable_certification_output_handoff')) or info.get('output_data_enabled'))
    if not uses:
        _validate_handoff_declaration(order,master,info,qty,source_progress,planned_batch,allow_topup_batch)
        if sources:frappe.throw('This Work Order is not configured for exact progress handoff')
        return [dict(source_progress=None,material_run=None,qty=qty)]
    if sources is None:
        _validate_handoff_declaration(order,master,info,qty,source_progress,planned_batch,allow_topup_batch)
        sources=[dict(source_progress=source_progress,qty=qty)]
    try:result=validate_sources(info['progress_choices'],sources,qty)
    except ValueError as error:frappe.throw(str(error))
    if info['batch_controlled']:
        if not planned_batch or frappe.db.get_value('Batch',planned_batch,'item')!=order.production_item:
            frappe.throw('Scan the planned ERPNext Batch belonging to this finished Item')
    elif planned_batch:frappe.throw('Do not enter a Batch for a non-Batch-controlled Item')
    if frappe.db.get_value('UOM',master.stock_uom,'must_be_whole_number') and any(abs(r['qty']-round(r['qty']))>EPS for r in result):
        frappe.throw('Each tranche quantity must use whole Stock UOM quantities')
    return result


def _bundle_data(order,cycle,info,sources,profile):
    if not info.get('output_data_enabled'):return None
    from cfg_kanban.services.adhoc_tasks import company_allowed
    from cfg_kanban.services.finished_certificate_data import bundle_snapshot
    if not company_allowed(profile,order.company):frappe.throw('Company is outside this operator scope',frappe.PermissionError)
    return bundle_snapshot(order,cycle,sources)


def _pending_bundle(tag_code,container_code):
    keys=tuple(sorted({identity_key(c) for c in (tag_code,container_code) if c}))
    if not keys:return None
    marks=','.join(['%s']*len(keys))
    rows=frappe.db.sql("select * from `tabCFG Kanban Output Declaration` where status in ('Declared','Bound to Draft') "
        +'and (active_tag_key in ('+marks+') or active_container_key in ('+marks+')) order by name for update',keys+keys,as_dict=True)
    if len(rows)>1:frappe.throw('These identities belong to different pending bundles; scan the correct tag/bin')
    return frappe.get_doc(DT,rows[0].name) if rows else None


def _can_append_bundle(row,order,card):
    if (row.work_order!=order.name or row.company!=order.company or row.item_code!=order.production_item
            or row.stock_uom!=frappe.db.get_value('Item',order.production_item,'stock_uom') or row.workstation!=card.current_station):
        frappe.throw('Existing pending bin/tag must belong to this exact Work Order, Company, Item, UOM and packing station')
    if row.status!='Declared' or row.stock_entry:
        frappe.throw('This bundle is already bound to a Manufacture Draft; post/discard through controlled recovery before topping it up')
    if frappe.db.table_exists('CFG Certificate Input'):
        from cfg_kanban.services.certificate_inputs import protect_declaration
        protect_declaration(row)
    return row


def _append_bundle(row,order,cycle,master,card,profile,session,info,step,batch,tag,container,notes,action_key):
    from cfg_kanban.services.output_bundle_model import increments
    _can_append_bundle(row,order,card)
    if (tag and tag!=row.tag_code) or (container and container!=row.container_code):
        frappe.throw('Keep the exact tag and bin of this existing bundle; do not move or replace its identity')
    if (row.planned_batch or '')!=(batch or '') or row.warehouse!=(master.destination_warehouse or order.fg_warehouse):
        frappe.throw('Existing bundle Batch or Warehouse differs; use a separate bin/tag')
    # Recheck all original proof and quantity allocations before appending anything.
    if row.source_progress:validate_bundle_sources(row,order,current=True)
    previous=bundle_allocations(row)
    if bool(all(r.get('source_progress') for r in previous)) != bool(all(r.get('source_progress') for r in step['sources'])):
        frappe.throw('Existing bundle and new output use different exact-source policies; use controlled recovery')
    steps=increments(row)
    for old in steps:
        if old.get('legacy'):
            old.update(operator=row.operator,operator_session=row.operator_session,terminal_user=row.terminal_user,
                workstation=row.workstation,declared_on=str(row.declared_on),action_key=row.idempotency_key,
                request_fingerprint=row.request_fingerprint)
    step['notes']=str(notes or '').strip();steps.append(step)
    proposed=dict(row.as_dict(),qty=flt(row.qty)+step['qty'],bundle_increments_json=frappe.as_json(dict(version=1,increments=steps)))
    sources=bundle_allocations(proposed)
    data=_bundle_data(order,cycle,info,sources,profile)
    if bool(row.get('output_certificate_data_json'))!=bool(data):
        frappe.throw('The saved bundle and new output use different inherited-field policies; use controlled recovery')
    if data:
        from cfg_kanban.services.finished_certificate_data import validate_declaration,projection
        from cfg_kanban.services.finished_certificate_model import require_compatible
        old=validate_declaration(row,order,cycle,lock=True)
        try:require_compatible(projection(old),projection(data))
        except ValueError as error:frappe.throw(str(error))
    if row.get('production_output_claim'):
        from cfg_kanban.services.production_output_topups import claim_output
        claim=claim_output(order,master,row.container_code or row.tag_code,batch,**({'output_data':data} if data else {}))
        if claim.name!=row.production_output_claim:frappe.throw('The existing output claim changed; rescan')
    else:_identity(row.tag_code,row.container_code,row.company,row.warehouse,declaration=row.name)
    before=flt(row.qty)
    row.qty=proposed['qty'];row.bundle_increments_json=proposed['bundle_increments_json']
    row.output_certificate_data_json=frappe.as_json(data) if data else None
    row.flags.controlled_output_declaration=True;row.save(ignore_permissions=True)
    _bundle_audit(row,step,info,profile,session,action_key,before)
    return dict(name=row.name,qty=step['qty'],bundle_qty=row.qty,status=row.status,duplicate=False)


def _bundle_audit(row,step,info,profile,session,action_key,before=0):
    payload=dict(declaration=row.name,work_order=row.work_order,request_fingerprint=step['request_fingerprint'],
        operation=info['operation'],reported_good=info['reported_good_qty'],station_available_before=info['available_qty'],
        tag=row.tag_code,bin=row.container_code,added_qty=step['qty'],bundle_qty_before=before,bundle_qty_after=row.qty,
        sources=step['sources'])
    audit=record('Finished Output Declared' if before<=EPS else 'Finished Output Bundle Added',cycle=row.kanban_cycle,
        reference_doctype=DT,reference_name=row.name,qty=step['qty'],operator=profile.employee,
        operator_session=session.name,terminal_user=session.terminal_user,payload=payload,idempotency_key=action_key)
    saved=frappe.parse_json(audit.payload_json)
    if saved.get('request_fingerprint')!=step['request_fingerprint'] or saved.get('declaration')!=row.name:
        frappe.throw('This action token was already used for different bundle data; nothing was added')


def validate_bundle_sources(row,order,jobs=None,current=False):
    sources=bundle_allocations(row)
    if not sources or any(not s['source_progress'] for s in sources):
        frappe.throw('This bundle has no complete exact production source allocation; use controlled recovery')
    jobs=jobs if jobs is not None else _final_jobs(order,current)[1]
    names={j.name for j in jobs}
    from cfg_kanban.services.output_bundle_model import used_quantities
    try:used=used_quantities(_declarations(order.name,current))
    except ValueError as error:frappe.throw(str(error))
    result=[]
    for source in sources:
        progress=frappe.get_doc('CFG Kanban Operation Progress',source['source_progress'])
        if (progress.get('cancelled') or progress.linked_job_card not in names or not progress.material_run
                or used.get(progress.name,0)>flt(progress.good_qty)+EPS):
            frappe.throw('Declared source output was reduced, cancelled or no longer belongs to the final operation')
        run=frappe.get_doc('CFG Kanban Operation Material Run',progress.material_run)
        if (run.status!='Progress Posted' or run.work_order!=order.name or run.progress!=progress.name
                or source.get('material_run') and source['material_run']!=run.name):
            frappe.throw('Exact source Material Run changed; reconcile before posting or certification')
        result.append(dict(source,material_run=run.name,progress=progress))
    return result


def source_has_declarations(work_order,progress_name):
    return any(s['source_progress']==progress_name for row in _declarations(work_order)
        if row.status not in ('Cancelled','Voided') for s in bundle_allocations(row))


@frappe.whitelist()
def preview_output_bundle(station_scan,work_order,qty,operator_session_token=None,group_key=None,source_progress=None,destination_scan=None):
    _bundle_schema()
    card,profile,_session=_station(station_scan,operator_session_token,'report_progress')
    order,cycle,master=_order(work_order,lock=True);_validate_order(order,cycle,master,card)
    info=availability(order,master,card.current_station,current=True)
    require_operator(operator_session_token,'report_progress',operation=info['operation'],workstation=card.current_station)
    from cfg_kanban.services.output_bundle_model import plan,positive,shared_key
    choices=info['progress_choices']
    if info.get('output_data_enabled'):
        from cfg_kanban.services.adhoc_tasks import company_allowed
        if not company_allowed(profile,order.company):frappe.throw('Company is outside this operator scope',frappe.PermissionError)
    if destination_scan:
        destination=canonical_output_code(normalize_physical_code(destination_scan))
        pending=_pending_bundle(destination,None) or _pending_bundle(None,destination)
        target=None
        if pending:
            _can_append_bundle(pending,order,card)
            if pending.get('output_certificate_data_json'):
                from cfg_kanban.services.finished_certificate_data import summary
                target=summary(pending.output_certificate_data_json)
            elif info.get('output_data_enabled'):target=dict(fields=[])
        else:
            from cfg_kanban.services.production_output_topups import preview
            target=preview(order,master,destination)
        if target and info.get('output_data_enabled'):
            match=shared_key(target.get('fields') or [])
            choices=[row for row in choices if shared_key(row.get('fields') or [])==match]
    try:
        qty=positive(qty)
        if qty>info['available_qty']+EPS:frappe.throw('Bundle exceeds reported good quantity still available at this station')
        result=plan(choices,qty,group_key,source_progress)
    except ValueError as error:frappe.throw(str(error))
    if not result['needs_group']:
        # Prove every selected source now; confirmation repeats this against locked availability.
        if info.get('output_data_enabled'):
            data=_bundle_data(order,cycle,info,result['sources'],profile)
            from cfg_kanban.services.finished_certificate_data import summary
            result.update(summary(data))
    return dict(work_order=order.name,stock_uom=master.stock_uom,available_qty=info['available_qty'],
        station_good_qty=info['station_good_qty'],pending_declared_qty=info['pending_declared_qty'],
        already_received_qty=info['already_received_qty'],**result)
