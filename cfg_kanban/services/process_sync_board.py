"""One approved read provider for Process Synchronization Floor and paired TVs.

Facts are bulk-read through the authorizing office user's native row/field rules.
No state refresh, QC creation, material posting or operational action runs here.
"""
import copy
import hashlib
import json
import time
from collections import Counter

import frappe
from frappe.model import get_permitted_fields
from frappe.utils import now_datetime,get_datetime
from cfg_kanban.services import dashboard_lists as lists
from cfg_kanban.services import production_resource_model as model
from cfg_kanban.services.display_read_access import readable_rows

VIEW='Process Synchronization Board';MODE='process_synchronization'
RESOURCE='CFG Kanban Production Resource';CYCLE='CFG Kanban Resource Cycle';FILL='CFG Kanban Operation Hopper Fill'
COLUMNS={
 'resource_name':('Resource Name','text'),'resource_type':('Resource Type','text'),'status':('Current Status','text'),
 'quantity':('Reported Material Quantity','quantity'),'capacity':('Configured Capacity','text'),
 'fill_percent':('Reported Fill Percentage','percent'),'batch':('Batch','text'),
 'operator':('Current Operator','text'),'operation':('Current Operation','text'),
 'department':('Responsible Department','text'),'qc_status':('QC Status','text'),
 'next_action':('Next Action','text'),'state_minutes':('Time in Current State','minutes'),
 'waiting_minutes':('Waiting Duration','minutes'),'blocking_reason':('Blocking Reason','text'),
 'resource_cycle':('Resource Cycle','text'),'work_order':('Work Order','text'),'location':('Physical Location','text'),
}
DEFAULT_COLUMNS=[('resource_name',15),('status',15),('quantity',10),('capacity',10),('fill_percent',8),
 ('qc_status',10),('next_action',20),('operator',10),('state_minutes',8)]
R_FIELDS=['name','resource_name','resource_type','active','company','kanban_master','handling_unit','capacity','capacity_uom','capacity_stock_qty','stock_uom','current_cycle','readiness_state','hold_kind','hold_reason','state_since','resource_sequence','filling_operation','consuming_operation','physical_location','production_line','responsible_department','require_qc_release']
C_FIELDS=['name','production_resource','active_resource_key','company','kanban_master','kanban_cycle','work_order','handling_unit','hopper_fill','source_execution','source_material_run','source_progress','stock_uom','status','state_since','policy_json','active_consuming_run','qc_task','filling_operator','last_consuming_operator','empty_confirmed_on','cleaned_on','batch_no']
F_FIELDS=['name','handling_unit','current_handling_unit','current_work_order','status','qty','used_qty','cleared_qty','reserved_qty','stock_uom','source_progress']
T_FIELDS=['name','resource_cycle','status','qc_result','verification_required','verified_on','verified_by','completed_by','started_by','started_on','completed_on','allow_conditional_release']


def configuration(profile):
    if not profile.company:frappe.throw('Process Synchronization Board requires a Company')
    if profile.access_mode!='Read Only':frappe.throw('Process Synchronization Board is read only')
    config=dict(layout=profile.get('sync_layout')or'Resource Tiles',
        page_rows=lists.integer(profile.get('sync_tiles_per_page'),4,1,12,'Resources per page'),
        columns=lists.columns(profile.get('sync_columns'),COLUMNS,DEFAULT_COLUMNS,VIEW),
        tile_columns=lists.integer(profile.get('sync_tile_columns'),2,1,4,'Tile columns'),
        text_scale=lists.integer(profile.get('sync_text_scale'),100,75,150,'Resource text scale'),
        refresh=lists.integer(profile.get('refresh_interval_seconds'),5,5,300,'Refresh interval'),
        sort=profile.get('sync_sort')or'Resource Sequence',rules={})
    if config['layout']not in ('Resource Tiles','Horizontal Rows','List','Process Stages'):frappe.throw('Select a supported Resource Layout')
    if config['sort']not in ('Resource Sequence','Next Action Priority','State Age'):frappe.throw('Select a supported resource order')
    required={'resource_name','status','next_action'}
    if not required<={r['key']for r in config['columns']}:frappe.throw('Keep Resource Name, Current Status and Next Action visible')
    ids=[r.production_resource for r in profile.get('sync_resources')or[]if r.enabled]
    if len(ids)!=len(set(ids))or len(ids)>50:frappe.throw('Select at most 50 distinct production resources')
    for row in profile.get('sync_rules')or[]:
        status=row.resource_status
        if status not in model.STATUSES or status in config['rules']:frappe.throw('Use one display rule per actual resource status')
        color=row.display_colour or model.DEFAULTS[status][0]
        if len(color)!=7 or color[0]!='#'or any(c not in '0123456789abcdefABCDEF'for c in color[1:]):frappe.throw('Display colours must be #RRGGBB values')
        warning=lists.integer(row.warning_minutes,0,0,10080,'Warning threshold');critical=lists.integer(row.critical_minutes,0,0,10080,'Critical threshold')
        if warning and critical and critical<warning:frappe.throw('Critical waiting threshold must not precede its warning threshold')
        config['rules'][status]=dict(color=color,label=row.display_label or status,next_action=row.next_action or model.DEFAULTS[status][1],
            responsible=row.responsible_operation or '',priority=lists.integer(row.display_priority,model.DEFAULTS[status][3],0,100,'Display priority'),warning=warning,critical=critical)
    return config


def _fields(doctype,fields,user):
    allowed=set(get_permitted_fields(doctype,user=user,permission_type='read',ignore_virtual=True))
    if not set(fields)<=allowed:frappe.throw('The board reader cannot read required '+doctype+' fields',frappe.PermissionError)


def _read(doctype,fields,filters,user,deps,limit=1000):
    _fields(doctype,fields,user)
    rows=readable_rows(doctype,user=user,fields=fields,filters=filters,limit_page_length=limit+1)
    if len(rows)>limit:frappe.throw('Resource board scope is too large; narrow the profile')
    deps.append(dict(doctype=doctype,fields=fields,names=[r.name for r in rows]))
    return rows


def _linked(doctype,fields,names,user,deps):
    names={n for n in names if n}
    if not names:return {}
    rows=_read(doctype,fields,{'name':['in',sorted(names)]},user,deps)
    if {r.name for r in rows}!=names:frappe.throw('Required resource production/QC evidence is not readable; no readiness can be displayed',frappe.PermissionError)
    return {r.name:r for r in rows}


def validate_scope(profile,user):
    config=configuration(profile)
    frappe.has_permission(RESOURCE,'read',user=user,throw=True)
    if not readable_rows('Company',user=user,fields=['name'],filters={'name':profile.company},limit_page_length=1):frappe.throw('Board Company is not readable',frappe.PermissionError)
    return config


def _minutes(value,now):
    return max(0,(now-get_datetime(value)).total_seconds()/60)if value else 0


def _build(profile,user,config):
    deps=[];filters={'company':profile.company}
    for attr,key in [('sync_master','kanban_master'),('sync_resource_type','resource_type'),('sync_production_line','production_line')]:
        if profile.get(attr):filters[key]=profile.get(attr)
    selected={r.production_resource:r.display_order for r in profile.get('sync_resources')or[]if r.enabled}
    if selected:filters['name']=['in',list(selected)]
    resources=_read(RESOURCE,R_FIELDS,filters,user,deps,50)
    if selected and set(selected)!={r.name for r in resources}:frappe.throw('Selected resources must match Company/filter scope and reader permissions',frappe.PermissionError)
    units=_linked('CFG Kanban Handling Unit',['name','production_resource','handling_unit_id','identity_state','quality_state','movement_state','operation_wip_qty','operation_wip_reserved_qty'],[r.handling_unit for r in resources],user,deps)
    cycles=_linked(CYCLE,C_FIELDS,[r.current_cycle for r in resources],user,deps)
    fills=_linked(FILL,F_FIELDS,[r.hopper_fill for r in cycles.values()],user,deps)
    tasks=_linked('CFG Kanban Process Task',T_FIELDS,[r.qc_task for r in cycles.values()],user,deps)
    production=_linked('CFG Kanban Cycle',['name','status','blocked','company'],[r.kanban_cycle for r in cycles.values()],user,deps)
    orders=_linked('Work Order',['name','docstatus','status','company'],[r.work_order for r in cycles.values()],user,deps)
    runs=_linked('CFG Kanban Operation Material Run',['name','opened_by_operator','opened_on','operation','status','process_execution'],[r.active_consuming_run for r in cycles.values()],user,deps)
    executions=_linked('CFG Kanban Process Execution',['name','operation','status','started_on','operator'],[r.source_execution for r in cycles.values()]+[r.process_execution for r in runs.values()],user,deps)
    types=_linked('CFG Kanban Production Resource Type',['name','shape'],[r.resource_type for r in resources],user,deps)
    employees={r.filling_operator for r in cycles.values()}|{r.last_consuming_operator for r in cycles.values()}|{r.started_by for r in tasks.values()}|{r.opened_by_operator for r in runs.values()}|{r.operator for r in executions.values()}
    people={};warnings=[]
    if any(employees) and frappe.has_permission('Employee','read',user=user):
        try:people={r.name:r.employee_name for r in _read('Employee',['name','employee_name'],{'name':['in',sorted(x for x in employees if x)]},user,deps)}
        except frappe.PermissionError:warnings.append('Employee names are unavailable; approved operational Employee references are shown')
    now=now_datetime();rows=[]
    for resource in resources:
        occ=cycles.get(resource.current_cycle);fill=fills.get(occ.hopper_fill)if occ else None
        task=tasks.get(occ.qc_task)if occ else None;unit=units[resource.handling_unit]
        policy=frappe.parse_json(occ.policy_json)if occ else resource
        state,reason=model.state(resource,occ,fill,task,policy,unit=unit,production_cycle=production.get(occ.kanban_cycle)if occ else None,
            work_order=orders.get(occ.work_order)if occ else None,source_execution=executions.get(occ.source_execution)if occ else None,consuming_execution=executions.get(runs[occ.active_consuming_run].process_execution)if occ and occ.active_consuming_run else None)
        try:qty=model.balance(fill)['remaining_qty']if fill else None if occ or state=='Reconciliation Required'else 0
        except (TypeError,ValueError):qty=None
        rule=config['rules'].get(state)or dict(color=model.DEFAULTS[state][0],label=state,next_action=model.DEFAULTS[state][1],responsible='',priority=model.DEFAULTS[state][3],warning=0,critical=0)
        since=occ.state_since if occ else resource.state_since
        # Reserved material becomes Filling only when native operation start exists.
        if state=='Filling'and occ and executions[occ.source_execution].started_on:since=executions[occ.source_execution].started_on
        if state=='QC Testing'and task and task.started_on:since=task.started_on
        if state=='Packaging Consumption'and occ and occ.active_consuming_run:
            destination=executions[runs[occ.active_consuming_run].process_execution]
            if destination.started_on:since=destination.started_on
        age=_minutes(since,now);warning='Critical'if rule['critical']and age>=rule['critical']else'Warning'if rule['warning']and age>=rule['warning']else''
        op=resource.filling_operation if state in ('Available','Reserved for Filling','Filling','Cleaning Required')else resource.consuming_operation
        actor=executions[occ.source_execution].operator if occ and state=='Filling'else None
        if state=='QC Testing':actor=task.started_by or task.completed_by if task else None
        if state=='Packaging Consumption'and occ:actor=executions[runs[occ.active_consuming_run].process_execution].operator if occ.active_consuming_run else None
        rows.append(dict(name=resource.name,resource_name=resource.resource_name,resource_type=resource.resource_type,
            shape=types[resource.resource_type].shape,status=state,display_label=rule['label'],color=rule['color'],next_action=rule['next_action'],
            operation=rule['responsible']or op,department=resource.responsible_department,operator=people.get(actor,actor or'Not started'),
            quantity=qty,uom=occ.stock_uom if occ else resource.stock_uom,capacity=str(policy.get('capacity'))+' '+str(policy.get('capacity_uom')),
            fill_percent=model.percentage(qty,policy.get('capacity_stock_qty'))if qty is not None else None,
            batch=occ.batch_no if occ else None,qc_status=(task.qc_result+' · '+task.status)if task else'Pending fill'if resource.get('require_qc_release')else'Not required',
            resource_cycle=occ.name if occ else None,work_order=occ.work_order if occ else None,location=resource.physical_location,
            state_minutes=age,waiting_minutes=age if state in ('Available','Awaiting QC','Awaiting Verification','Cleaning Required','QC Hold','Maintenance Hold','Reconciliation Required')else 0,
            blocking_reason=reason,waiting_alert=warning,priority=rule['priority'],sequence=selected.get(resource.name,resource.resource_sequence or 0),
            state_since=str(since or'')))
    if config['sort']=='Next Action Priority':rows.sort(key=lambda r:(r['priority'],r['sequence'],r['name']))
    elif config['sort']=='State Age':rows.sort(key=lambda r:(-r['state_minutes'],r['sequence'],r['name']))
    else:rows.sort(key=lambda r:(r['sequence'],r['name']))
    counts=Counter(r['status']for r in rows)
    return dict(rows=rows,dependencies=deps,created=time.time(),updated_at=str(now),warnings=warnings,
        statistics=dict(ready_to_fill=counts['Available'],awaiting_qc=counts['Awaiting QC']+counts['QC Testing'],
            awaiting_verification=counts['Awaiting Verification'],ready_for_consumption=counts['QC Released']+counts['Ready for Consumption'],
            consuming=counts['Packaging Consumption']+counts['Reserved for Consumption'],cleaning=counts['Cleaning Required'],holds=sum(counts[s]for s in ('QC Hold','Maintenance Hold','Reconciliation Required','Unavailable'))))


def _revalidate(cached,profile,user):
    for scope in cached['dependencies']:
        _fields(scope['doctype'],scope['fields'],user)
        if not scope['names']:continue
        filters={'name':['in',scope['names']]}
        if scope['doctype']==RESOURCE:filters['company']=profile.company
        rows=readable_rows(scope['doctype'],user=user,fields=['name'],filters=filters,limit_page_length=len(scope['names'])+1)
        if set(scope['names'])!={r.name for r in rows}:frappe.throw('Resource board source permissions changed',frappe.PermissionError)


def snapshot(profile,user):
    config=validate_scope(profile,user)
    revision=frappe.cache.get_value('cfg-resource-revision:'+profile.company)or''
    basis=json.dumps(dict(site=frappe.local.site,user=user,profile=profile.as_dict(),revision=revision,version=1),sort_keys=True,default=str)
    key='cfg-process-sync:'+hashlib.sha256(basis.encode()).hexdigest()
    cached=lists.cached(key,lambda:_build(profile,user,config),ttl=2)
    _revalidate(cached,profile,user)
    result=copy.deepcopy(cached);elapsed=max(0,time.time()-cached['created'])/60
    for row in result['rows']:
        row['state_minutes']+=elapsed
        if row['status']in('Available','Awaiting QC','Awaiting Verification','Cleaning Required','QC Hold','Maintenance Hold','Reconciliation Required'):row['waiting_minutes']+=elapsed
    return dict(mode=MODE,stations=[],rows=result['rows'],columns=config['columns'],statistics=result['statistics'],
        updated_at=result['updated_at'],data_age_seconds=max(0,time.time()-cached['created']),warnings=result['warnings'],today=str(now_datetime().date()),
        profile=dict(title=profile.profile_name,profile_name=profile.profile_name,view_type=VIEW,access_mode='Read Only',can_control_dispatch=False,
            refresh_seconds=config['refresh'],refresh_interval_seconds=config['refresh'],stale_seconds=min(30,max(12,config['refresh']*2+2)),page_rows=config['page_rows'],columns=config['tile_columns'],
            text_scale=config['text_scale'],layout=config['layout'],show_statistics=bool(profile.show_statistics)))
