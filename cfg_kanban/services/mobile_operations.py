"""Fixed personal-mobile operations over the owning Task, Logistics and Driver services.

HTTP stays Guest. Native ERP controllers execute only in the private worker.
No client-selected Python method, DocType, user, role, warehouse grant or token.
"""
import contextlib
import inspect
import json
import secrets

import frappe
from frappe.utils import cint, get_datetime, getdate, now_datetime
from cfg_kanban.services import mobile_identity as identity

TASK='CFG Kanban Task'
BASE='cfg_kanban.'
TASK_OPERATIONS={
 'task_form':('api.task.get_task_form',False), 'task_history':('api.task.get_task_progress',False),
 'task_start':('api.task.start',True),'task_progress':('api.task.progress',True),'task_complete':('api.task.complete',True),
 'task_verify':('api.task.verify',True),'task_reject':('api.task.reject',True),
 'task_team_context':('services.task_assignments.team_context',False),'task_reassign':('services.task_assignments.reassign',True),
 'task_gallery':('api.media.list_task_media',False),'task_photo_upload':('api.media.create_task_upload_url',True),
 'task_media_confirm':('api.media.confirm_task_upload',True),'task_media_remove':('api.media.archive_task_media',True),
 'task_media_view':('api.media.create_task_view_url',False),'task_progress_context':('services.adhoc_task_media.progress_context',False),
 'task_voice_upload':('services.task_voice.create_upload_url',True),'task_voice_confirm':('services.task_voice.confirm_upload',True),'task_voice_status':('services.task_voice.status',False),
 'task_voice_retry':('services.task_voice.retry_validation',True),'task_voice_view':('services.task_voice.view',False),
}
ADHOC_OPERATIONS={
 'adhoc_save':('services.adhoc_tasks.save_draft',True),'adhoc_publish':('services.adhoc_tasks.publish',True),
 'adhoc_photo_upload':('services.adhoc_task_media.create_upload_url',True),
}
LOGISTICS_OPERATIONS={
 'manifest_read':('api.logistics.get_manifest',False),'manifest_untagged':('services.dispatch_planning.confirm_dispatch_untagged_loaded',True),'manifest_scan':('api.logistics.scan_dispatch_tag',True),
 'manifest_remove':('api.logistics.remove_dispatch_tag',True),'manifest_prepare':('api.logistics.prepare_manifest',True),
 'manifest_requirements':('api.logistics.get_dispatch_requirements',False),'manifest_dispatch':('api.logistics.confirm_dispatch',True),
}
RECEIVING_OPERATIONS={name:('services.mobile_receiving.invoke',name in ('receive_transfer_scan','receive_transfer_confirm','receive_supplier_confirm')) for name in ('receive_list','receive_lookup','receive_transfer','receive_transfer_scan','receive_transfer_confirm','receive_supplier','receive_supplier_confirm')}
CUSTODY_OPERATIONS={name:('services.mobile_custody.invoke',name=='custody_perform') for name in
 ('custody_list','custody_context','custody_history','custody_people','custody_perform','custody_receipt','custody_requests')}
DRIVER_OPERATIONS={
 'driver_trip':('services.driver_routes.get_driver_trip',False),
 'driver_context':('services.driver_route_actions.driver_action_context',False),
 'driver_action':('services.driver_route_actions.perform_driver_action',True),
 'driver_reconcile':('services.driver_route_actions.reconcile_driver_action',False),
 'driver_quantities':('services.driver_route_actions.preview_driver_quantities',False),
 'driver_collection_preview':('services.driver_route_actions.preview_driver_collection',False),
 'driver_loose':('services.loose_tags.scan_loose_tag',True),
 'driver_stock':('services.route_delivery.route_stock_context',False),
 'driver_allocate':('services.route_delivery.allocate_route_stock',True),
 'driver_proof_upload':('api.media.create_delivery_proof_upload_url',True),
 'driver_proof_confirm':('api.media.confirm_delivery_proof_upload',True),
 'driver_proof_media':('api.media.list_delivery_proof_media',False),
 'driver_proof_view':('api.media.create_delivery_proof_view_url',False),
 'driver_proof_remove':('api.media.archive_delivery_proof_media',True),
 'driver_proof_stamp':('api.media.get_delivery_proof_camera_stamp',False),
 'driver_road':('services.google_route_application.driver_road_view',False),
}
LOCAL={'notification_open','adhoc_context','adhoc_draft','task_list','task_detail','logistics_list','logistics_lookup','driver_list'}
OPERATIONS={**TASK_OPERATIONS,**ADHOC_OPERATIONS,**LOGISTICS_OPERATIONS,**DRIVER_OPERATIONS,**RECEIVING_OPERATIONS,**CUSTODY_OPERATIONS}
WRITE={name for name,(_method,writing)in OPERATIONS.items()if writing}
DRIVER_ACTIONS=frozenset(('Start Route','Begin Delivery','Begin Open Sale','Verify Delivery Goods','Confirm Allocations','Create Delivery Note',
 'Open Proof','Submit Proof','Complete Stop','Collect Old Return','Request Stop Cancellation','Cancel Customer Stop','Add Assistant'))
TERMINAL={'Completed','Denied','Failed','Needs Review'}
RESULT_SECONDS=300


def panels(actor,company=None):
    s=actor['settings'];p=actor['profile'];roles={r.responsibility for r in p.responsibilities}
    from cfg_kanban.services.task_access import can_view_all_service_tasks
    all_roles=can_view_all_service_tasks(p)
    result=[]
    if s.allow_tasks:result.append('My Tasks')
    if s.allow_logistics:
        routes=frappe.get_all('CFG Kanban Logistics Route',filters={'active':1,'source_company':['in',identity._companies(actor['device'])]},fields=['dispatch_responsibility'])
        if any(all_roles or r.dispatch_responsibility in roles for r in routes):result.append('Logistics')
    if s.allow_driver and ('Customer Delivery'in roles or all_roles):result.append('Driver Route')
    if s.get('allow_receiving'):
        from cfg_kanban.services.mobile_receiving import enabled
        if any(enabled(actor,c) for c in ([company] if company else identity._companies(actor['device']))):result.append('Receive Stock')
    from cfg_kanban.services.mobile_access import grant
    companies=[company]if company else identity._companies(actor['device'])
    return [panel for panel in result if any(grant(p,c,panel)for c in companies)]


def _panel(operation):return 'Receive Stock' if operation.startswith('receive_') else 'Driver Route' if operation.startswith('driver_') else 'Logistics' if operation.startswith(('manifest_','logistics_')) else 'My Tasks'


def _actor(device_name,lock=False):
    s=identity.settings();d=frappe.get_doc(identity.DEVICE,device_name,for_update=lock)
    now=now_datetime()
    if d.state!='Active' or any(not d.get(k) or get_datetime(d.get(k))<=now for k in ('expires_on','session_expires_on','session_absolute_on')):identity.deny('Mobile device or session is no longer active')
    p,e=identity._profile(d.operator_profile,d.employee);identity.company_scope(p,identity._companies(d))
    session=frappe.get_doc('CFG Kanban Operator Session',d.operator_session)
    user=frappe.get_doc('User',s.terminal_user)
    if (not user.enabled or user.user_type!='System User' or session.terminal_user!=user.name or not session.active or session.operator_profile!=p.name or session.employee!=p.employee or not session.expires_on or get_datetime(session.expires_on)<=now):identity.deny('Mobile private terminal or session changed')
    if set(frappe.get_roles(user.name))-{'All','Guest','Desk User','Kanban Terminal'} or 'Kanban Terminal'not in frappe.get_roles(user.name):identity.deny('Mobile terminal must retain only its Kanban Terminal role')
    return dict(device=d,profile=p,employee=e,session=session,settings=s)


def _company(actor,company):
    if company not in identity._companies(actor['device']):identity.deny('This Company is outside this phone pairing')
    identity.company_scope(actor['profile'],[company])


def _task(actor,name,detail=False,document=None):
    task=document if document is not None else frappe.get_doc(TASK,name)
    _company(actor,task.company)
    from cfg_kanban.services.adhoc_tasks import company_allowed
    if not company_allowed(actor['profile'],task.company,task.responsible_role):identity.deny('This Task Company/responsibility is outside the operator authority')
    if 'My Tasks'not in panels(actor,task.company):identity.deny('My Tasks is disabled for this profile and Company')
    from cfg_kanban.services.task_access import can_view_service_task,can_access_service_task,can_assist_service_task
    from cfg_kanban.services.task_assignments import can_monitor
    if not ((can_access_service_task(task,actor['profile']) or (not task.get('adhoc_card') and (can_assist_service_task(task,actor['profile']) or can_monitor(task,actor['profile'])))) if detail else can_view_service_task(task,actor['profile'])):identity.deny('This Task is outside the paired employee scope')
    return task


def _driver(actor,args):
    name=args.get('trip_name')
    if not name:identity.deny('Select the exact Delivery Trip')
    trip=frappe.get_doc('CFG Kanban Delivery Trip',name);_company(actor,trip.company)
    if 'Driver Route'not in panels(actor,trip.company):identity.deny('Driver Route is disabled for this profile and Company')
    from cfg_kanban.services import driver_routes
    if not driver_routes.assigned(trip,actor['profile']):identity.deny('This Trip is not assigned to this employee or assistant')
    stop=next((r for r in trip.stops if r.stop_key==args.get('stop_key')),None)
    if args.get('stop_key') and not stop:identity.deny('The stop is outside this Trip')
    if args.get('delivery_session') or args.get('proof_name'):
        if not stop:identity.deny('Select the exact Trip stop for this delivery')
        session_name=args.get('delivery_session')
        if args.get('proof_name'):
            proof=frappe.get_doc('CFG Kanban Delivery Proof',args['proof_name']);session_name=proof.delivery_session
        session=frappe.get_doc('CFG Kanban Delivery Session',session_name)
        plans={r.dispatch_plan for r in trip.dispatch_plans if r.stop_key==stop.stop_key}
        if trip.open_route_plan:plans.add(trip.open_route_plan)
        if session.dispatch_plan not in plans or session.selling_company!=trip.company or session.customer!=stop.customer:
            identity.deny('The delivery session does not belong to this exact Trip, stop and customer')
        if session.route_stop:
            route_stop=frappe.get_doc('CFG Kanban Route Stop',session.route_stop)
            if route_stop.get('office_stop_key') != stop.stop_key:identity.deny('The open sale belongs to another stop')
    if args.get('dispatch_plan'):
        if not stop or args['dispatch_plan'] not in {r.dispatch_plan for r in trip.dispatch_plans if r.stop_key==stop.stop_key}|{trip.open_route_plan}:identity.deny('Plan is outside the selected Trip stop')
    _driver_authority(actor,trip)
    return trip


def _driver_authority(actor,trip):
    from cfg_kanban.services import driver_bridge as driver
    current=driver._actor(trip,actor['profile'],actor['session'])
    if not current or not frappe.has_permission(driver.policy.TRIP,'read',doc=trip,user=current['setup'].execution_user):identity.deny('Current Driver Route bridge Read permission is required')
    return current


def _manifest(actor,name):
    m=frappe.get_doc('CFG Kanban Movement Manifest',name);_company(actor,m.source_company)
    if 'Logistics'not in panels(actor,m.source_company):identity.deny('Logistics is disabled for this profile and Company')
    route=frappe.get_doc('CFG Kanban Logistics Route',m.logistics_route)
    from cfg_kanban.api.logistics import _require_route_responsibility
    _require_route_responsibility(actor['profile'],route.dispatch_responsibility,'dispatch')
    if not route.active or route.source_company!=m.source_company or route.source_warehouse!=m.source_warehouse:identity.deny('Manifest route or source warehouse changed')
    # Receipt/recovery and direct inward warehouse transfers are never mobile
    # actions. Optional outbound loading is restricted to an active vehicle.
    if m.dispatch_recovery_review:
        identity.deny('Recovery receiving requires the authorised shared terminal in Mobile Phase 1')
    if m.manifest_type=='Internal Warehouse Transfer' and m.internal_transfer_mode!='Goods in Transit':
        if m.destination_company!=m.source_company:
            identity.deny('Direct loading must stay in the same Company')
        from cfg_kanban.services.customer_delivery import _vehicle_warehouse
        _vehicle_warehouse(m.destination_warehouse,m.source_company)
    allowed={r.workstation for r in actor['profile'].allowed_workstations if r.workstation}
    if route.get('workstation') and allowed and route.workstation not in allowed:identity.deny('Route resource is outside the operator scope')
    return m,route


def authorize(actor,operation,args,*,from_storage=False):
    if not isinstance(operation,str) or (operation not in OPERATIONS and operation not in LOCAL):identity.deny('This operation is not available in Mobile Phase 1')
    if _panel(operation) not in panels(actor):identity.deny('This mobile panel is not enabled for this employee')
    if not isinstance(args,dict) or len(frappe.as_json(args))>250000:identity.deny('Invalid mobile request')
    if any(k in args for k in ('operator_session_token','user','terminal_user','employee','roles','method','doctype')):identity.deny('Mobile identity and execution targets are server-controlled')
    company=None
    if operation in CUSTODY_OPERATIONS:
        from cfg_kanban.services.mobile_custody import authorize as custody_authorize
        company=custody_authorize(actor,operation,args,from_storage=from_storage)
    if operation=='notification_open':
        from cfg_kanban.services.mobile_notifications import notice_reference
        company=notice_reference(actor,args.get('notice_id'))['company']
    if operation in RECEIVING_OPERATIONS:
        from cfg_kanban.services.mobile_receiving import authorize as receiving_authorize
        company=receiving_authorize(actor,operation,args)
    if operation.startswith('adhoc_'):
        from cfg_kanban.services import mobile_adhoc
        company=mobile_adhoc.authorize(actor,operation,args)
    if operation in ('task_team_context','task_reassign'):
        from cfg_kanban.services.task_assignments import can_manage
        task=frappe.get_doc(TASK,args.get('task_name'));_company(actor,task.company)
        if not can_manage(task,actor['profile']):identity.deny('Only a scoped Supervisor with verification authority can change Task responsibility')
        company=task.company
    if operation.startswith('task_') and operation not in ('task_list','task_team_context','task_reassign'):
        task=_task(actor,args.get('task_name'),detail=operation not in ('task_detail',))
        if operation=='task_detail':_task(actor,task.name,detail=True)
        if operation in WRITE and task.doctype_action_profile:identity.deny('Tasks with linked ERP document actions require the shared terminal in Mobile Phase 1')
        if operation=='task_photo_upload' and args.get('content_type')not in ('image/jpeg','image/png','image/webp'):identity.deny('Mobile task uploads must be supported photos')
        instruction_voice=operation=='task_voice_upload' and args.get('stage')=='instruction'
        if instruction_voice:
            from cfg_kanban.services.mobile_adhoc import instruction
            instruction(actor,task)
        elif operation in ('task_photo_upload','task_voice_upload'):
            if not task.started_on or task.status not in ('In Progress','Overdue','Correction Required'):identity.deny('Start the task before adding progress evidence')
            if args.get('stage')!='progress':identity.deny('Choose progress evidence for this started Task')
        company=task.company
    if operation.startswith('manifest_'):
        m,_route=_manifest(actor,args.get('manifest_name'));_logistics_setup(actor,m,_route);company=m.source_company
    if operation.startswith('driver_') and operation not in ('driver_list','driver_result'):
        trip=_driver(actor,args);company=trip.company
        if operation=='driver_action' and args.get('action')not in DRIVER_ACTIONS:identity.deny('This route action is outside the Mobile Phase 1 action list')
        if operation=='driver_proof_upload' and not str(args.get('content_type') or '').startswith('image/'):
            identity.deny('Mobile delivery evidence is photo/signature only; customer-delivery voice is outside Phase 1')
        if operation=='driver_action' and args.get('action')=='Submit Proof':
            payload=frappe.parse_json(args.get('payload')) if isinstance(args.get('payload'),str)else args.get('payload')or{}
            _driver(actor,dict(args,proof_name=payload.get('proof_name')))
    if operation in ('task_list','logistics_list','driver_list','logistics_lookup'):
        company=args.get('company');_company(actor,company)
    if operation=='driver_reconcile'and args.get('void_reason'):identity.deny('Void an uncertain request through the authorised office workflow')
    if company:
        from cfg_kanban.services.mobile_access import can_operate,grant
        if _panel(operation)not in panels(actor,company):identity.deny('This mobile panel is disabled for the selected Company')
        if (operation in WRITE or operation in ('custody_people','task_form','task_team_context','manifest_requirements')) and not can_operate(actor['profile'],company,_panel(operation)):identity.deny('This profile permits mobile viewing only for this Company and panel')
        if operation=='manifest_dispatch' and not cint(grant(actor['profile'],company,'Logistics').post_dispatch):identity.deny('Post Outbound Dispatch is not enabled in this profile mobile matrix')
        target='CFG Kanban Custody Item' if operation in CUSTODY_OPERATIONS else TASK if _panel(operation)=='My Tasks' else 'CFG Kanban Delivery Trip' if _panel(operation)=='Driver Route' else 'CFG Kanban Movement Manifest'
        allowed=frappe.permissions.get_allowed_docs_for_doctype(frappe.permissions.get_user_permissions(actor['session'].terminal_user).get('Company',[]),target)
        if allowed and company not in allowed:identity.deny('Company is outside the private terminal Company permissions')
    return company


@contextlib.contextmanager
def private(actor,user=None):
    if getattr(frappe.local,'request',None)is not None:identity.deny('Mobile operations require a private worker')
    previous=frappe.session.user;previous_mobile=getattr(frappe.local,'cfg_mobile_actor',None);frappe.set_user(user or actor['settings'].terminal_user);mark=identity.ACTOR.set(actor);frappe.local.cfg_mobile_actor=actor
    try:yield
    finally:identity.ACTOR.reset(mark);frappe.local.cfg_mobile_actor=previous_mobile;frappe.set_user(previous)


def _project(task):
    names=('name','task_name','company','status','due_on','priority','adhoc_card','assigned_employee','assigned_supervisor','original_assigned_employee','original_assigned_supervisor','adhoc_owner_name','started_by','started_on','completed_by','completed_on',
        'verified_by','verified_on','verification_status','verification_required','instructions','checklist','adhoc_brief','adhoc_safety','adhoc_prerequisites','adhoc_handover','progress_count','completion_notes')
    result = {k:task.get(k)for k in names}
    result['assigned_supervisor_name'] = (frappe.db.get_value('Employee',task.get('assigned_supervisor'),'employee_name') or task.get('assigned_supervisor')) if task.get('assigned_supervisor') else 'Unassigned'
    return result


def _task_detail(actor,args):
    task=_task(actor,args['task_name'],True)
    from cfg_kanban.api import task as api
    history=api.get_task_progress(task.name,None)
    from cfg_kanban.services.adhoc_task_media import gallery
    if task.adhoc_card:media=gallery(task.name,None)
    else:
        from cfg_kanban.api.media import list_task_media,create_task_view_url
        media=list_task_media(task.name,None)
        for row in media:
            if row.status=='available' and row.content_type.startswith('image/'):
                row['preview_url']=create_task_view_url(task.name,row.media_id,None)['url']
    policy=json.loads(task.adhoc_snapshot or '{}') if task.adhoc_card else dict(adhoc_progress_photos=10,adhoc_photo_max_mb=5,adhoc_voice_enabled=0)
    return dict(task=_project(task),helpers=[dict(employee=r.employee,employee_name=r.employee_name)for r in task.get('adhoc_helpers')or[]],history=history,media=media,
        evidence_policy={k:policy.get(k)for k in ('adhoc_progress_photos','adhoc_photo_max_mb','adhoc_voice_enabled','adhoc_voice_seconds','adhoc_voice_max_mb')})


def _task_list(actor,args):
    from cfg_kanban.api.task import get_open_tasks
    from cfg_kanban.services.adhoc_tasks import member
    rows=[]
    for row in get_open_tasks(None):
        if frappe.db.get_value(TASK,row.name,'company')!=args['company']:continue
        task=_task(actor,row.name)
        row=dict(row);row['company']=task.company
        row['owner_name']=task.get('adhoc_owner_name')or frappe.db.get_value('Employee',task.assigned_employee,'employee_name')or task.assigned_employee or 'Unassigned'
        row['helpers']=[dict(employee=r.employee,name=r.employee_name)for r in task.get('adhoc_helpers')or[]]
        row['directly_assigned']=bool(member(task,actor['profile'])) if task.adhoc_card else task.assigned_employee==actor['profile'].employee
        row['assignment_role']=row.get('assignment_role')or('Owner'if row['directly_assigned']else'Team member')
        if not task.adhoc_card:row.update(can_progress=bool(row.get('can_operate')or row.get('can_assist')),can_complete=bool((row.get('can_operate')or row.get('can_assist'))and actor['profile'].can_complete),can_view_detail=bool(row.get('can_view_detail')or row.get('can_operate')or row.get('can_assist')))
        rows.append(row)
    from cfg_kanban.services.mobile_access import can_operate
    if not can_operate(actor['profile'],args['company'],'My Tasks'):
        for row in rows:
            for flag in ('can_operate','can_assist','can_progress','can_complete','can_verify','can_manage','can_assign','can_resume_action','can_recover_action'):row[flag]=False
    rows.sort(key=lambda r:(not bool(r.get('started_on') and r['directly_assigned']),not r['directly_assigned'],str(r.get('due_on') or '9999'),r['name']))
    return rows


def _logistics_list(actor,args):
    from cfg_kanban.api.logistics import _responsibilities,_can_view_all
    roles=_responsibilities(actor['profile']);routes=frappe.get_all('CFG Kanban Logistics Route',filters={'active':1,'source_company':args['company']},fields=['name','dispatch_responsibility'])
    names=[r.name for r in routes if _can_view_all(actor['profile'])or r.dispatch_responsibility in roles]
    rows=frappe.get_all('CFG Kanban Movement Manifest',filters={'logistics_route':['in',names or ['__none__']],'source_company':args['company'],'state':['not in',['Received','Cancelled']]},
        fields=['name','logistics_route','source_company','source_warehouse','destination_warehouse','state','internal_transfer_mode','manifest_type','dispatch_recovery_review'],limit_page_length=100,order_by='modified desc')
    result=[]
    for row in rows:
        try:
            manifest,route=_manifest(actor,row.name);_logistics_setup(actor,manifest,route)
        except frappe.PermissionError:continue
        result.append(row)
    return result


def _logistics_authority(actor,route):
    from cfg_kanban.services import permission_bridge as bridge,permission_bridge_model as model
    name=frappe.db.get_value(bridge.BRIDGE,{'company':route.source_company,'enabled':1,'allow_mobile_logistics':1},'name')
    if not name:identity.deny('Enable reviewed Mobile Logistics in this Company Permission Bridge')
    setup=frappe.get_doc(bridge.BRIDGE,name)
    executor=frappe.get_doc('User',setup.execution_user)
    if not executor.enabled or executor.user_type!='System User' or executor.name in ('Administrator','Guest',actor['settings'].terminal_user):identity.deny('Use an enabled, dedicated Company bridge execution user')
    context=dict(company=route.source_company,responsibility=route.dispatch_responsibility,workstation=route.get('workstation'),operation=route.get('operation'))
    assignments=actor['profile'].get('erp_bridge_roles')or[]
    active={r.erp_role for r in assignments if r.erp_role and not frappe.get_doc('Role',r.erp_role).disabled}
    selected=model.selected_roles(assignments,context,active,getdate())
    if not selected:identity.deny('Assign active mirrored ERP roles for this outbound Company and route responsibility')
    roles=sorted(set(selected) | (set(frappe.get_roles(actor['session'].terminal_user)) & {'All','Desk User'}))
    permission=dict(roles=roles,terminal_user=actor['session'].terminal_user,context=context)
    return setup,permission


def _logistics_check(permission,setup,doctype,right,doc=None,fields=()):
    from cfg_kanban.services import permission_bridge as bridge
    bridge.check(permission,doctype,right,doc,fields)
    if not frappe.has_permission(doctype,right,doc=doc,user=setup.execution_user):identity.deny('The private Logistics executor cannot '+right+' '+doctype)


def _logistics_setup(actor,m,route):
    setup,permission=_logistics_authority(actor,route)
    _logistics_check(permission,setup,m.doctype,'read',m,('logistics_route','source_company','source_warehouse','destination_warehouse','state','lines'))
    _logistics_check(permission,setup,'Warehouse','read',frappe.get_doc('Warehouse',m.source_warehouse))
    from cfg_kanban.services.permission_bridge import check
    for line in m.lines:
        check(permission,line.doctype,'read',m,fields=('handling_unit','item_code','batch_no','stock_uom','dispatch_qty','loading_confirmed','line_kind'),permission_meta=frappe.get_meta(m.doctype))
    return setup,permission


def _logistics_visible(actor,name):
    manifest,route=_manifest(actor,name)
    _logistics_setup(actor,manifest,route)
    return manifest


def _dispatch_inputs(permission,doctype,values):
    """Check only client-supplied ERP inputs; native builder owns computed fields."""
    from cfg_kanban.services import permission_bridge as bridge
    values=frappe.parse_json(values) if isinstance(values,str) else values or {}
    if not isinstance(values,dict) or set(values)-{'parent','tables'}:identity.deny('Invalid required ERP input envelope')
    parent=values.get('parent')or{};tables=values.get('tables')or{}
    if not isinstance(parent,dict) or not isinstance(tables,dict):identity.deny('Invalid required ERP inputs')
    meta=frappe.get_meta(doctype)
    bridge.check(permission,doctype,'create',fields=tuple(parent)+tuple(tables))
    for fieldname,rows in tables.items():
        field=meta.get_field(fieldname)
        if not field or field.fieldtype not in ('Table','Table MultiSelect') or not isinstance(rows,list):identity.deny('Invalid required ERP table')
        for row in rows:
            if not isinstance(row,dict):identity.deny('Invalid required ERP row')
            bridge.check(permission,field.options,'create',fields=tuple(row),permission_meta=meta)



def _result_scope(actor,operation,args):
    if operation not in DRIVER_OPERATIONS:return None
    from cfg_kanban.services import driver_bridge as driver
    trip=_driver(actor,args)
    return driver._fingerprint(_driver_authority(actor,trip))


def _current_result(actor,operation,value,args=None):
    """An already-calculated list cannot retain access revoked since calculation."""
    if operation=='notification_open':
        from cfg_kanban.services.mobile_notifications import notice_reference
        return notice_reference(actor,args.get('notice_id'))
    if operation in ('receive_list','receive_lookup'):
        from cfg_kanban.services.mobile_receiving import invoke as receiving_invoke
        return receiving_invoke(actor,operation,args,None)
    if operation=='adhoc_context':
        from cfg_kanban.services.mobile_adhoc import current_context
        return current_context(actor,args,value)
    checks={'task_list':lambda row:_task(actor,row['name']),
            'logistics_list':lambda row:_logistics_visible(actor,row['name']),
            'driver_list':lambda row:_driver(actor,dict(trip_name=row['name']))}
    check=checks.get(operation)
    if not check:return value
    rows=value.get('trips',[]) if operation=='driver_list' else value
    visible=[]
    for item in rows:
        try:check(item)
        except (frappe.PermissionError,frappe.DoesNotExistError):continue
        visible.append(item)
    return dict(value,trips=visible) if operation=='driver_list' else visible


def _invoke(actor,operation,args,nonce):
    if operation in CUSTODY_OPERATIONS:
        from cfg_kanban.services.mobile_custody import invoke
        return invoke(actor,operation,args,nonce)
    if operation=='notification_open':
        from cfg_kanban.services.mobile_notifications import notice_reference
        return notice_reference(actor,args.get('notice_id'),opened=True)
    if operation in RECEIVING_OPERATIONS:
        from cfg_kanban.services.mobile_receiving import invoke as receiving_invoke
        return receiving_invoke(actor,operation,args,nonce)
    if operation in ('adhoc_context','adhoc_draft'):
        from cfg_kanban.services import mobile_adhoc
        return (mobile_adhoc.context if operation=='adhoc_context' else mobile_adhoc.draft)(actor,args)
    if operation=='task_list':return _task_list(actor,args)
    if operation=='task_detail':return _task_detail(actor,args)
    if operation=='logistics_list':return _logistics_list(actor,args)
    if operation=='logistics_lookup':
        from cfg_kanban.services.logistics_foundation import resolve_logistics_scan
        scan=str(args.get('scan_value')or'').strip()
        if frappe.db.exists('CFG Kanban Movement Manifest',scan):
            m=_logistics_visible(actor,scan);return dict(kind='manifest',name=m.name)
        result=resolve_logistics_scan(scan)
        if not result or result.get('identity_type')!='Handling Unit':identity.deny('Scan an existing outbound manifest or active Stock Tag')
        unit=frappe.get_doc('CFG Kanban Handling Unit',result['name'])
        warehouse=frappe.get_doc('Warehouse',unit.current_warehouse)
        _company(actor,warehouse.company)
        from cfg_kanban.api.logistics import _responsibilities,_can_view_all
        roles=_responsibilities(actor['profile'])
        routes=frappe.get_all('CFG Kanban Logistics Route',filters={'active':1,'source_company':args['company'],'source_warehouse':unit.current_warehouse},fields=['dispatch_responsibility'])
        if warehouse.company!=args['company'] or not any(_can_view_all(actor['profile'])or r.dispatch_responsibility in roles for r in routes):identity.deny('Tag warehouse is outside the authorised outbound routes')
        route=frappe.get_doc('CFG Kanban Logistics Route',next(r.name for r in frappe.get_all('CFG Kanban Logistics Route',filters={'active':1,'source_company':args['company'],'source_warehouse':unit.current_warehouse},fields=['name','dispatch_responsibility'])if _can_view_all(actor['profile'])or r.dispatch_responsibility in roles))
        setup,permission=_logistics_authority(actor,route)
        fields=('handling_unit_id','item_code','batch_no','stock_uom','current_qty','current_warehouse','state','expiry_date','inherited_certificate_data_json')
        _logistics_check(permission,setup,'Warehouse','read',warehouse)
        _logistics_check(permission,setup,unit.doctype,'read',unit,fields)
        data=dict(handling_unit=unit.name,expiry_date=str(unit.expiry_date)[:10] if unit.get('expiry_date') else None,fields=[])
        if unit.get('inherited_certificate_data_json') or (unit.tag_kind=='Reusable Container' and unit.reusable_container_role=='Production Output Container'):
            from cfg_kanban.services.finished_certificate_data import scan_summary
            data=scan_summary(unit)
        if data.get('handling_unit') and data['handling_unit'] != unit.name:
            fill=frappe.get_doc('CFG Kanban Handling Unit',data['handling_unit'])
            _logistics_check(permission,setup,fill.doctype,'read',fill,fields)
        result={k:unit.get(k)for k in ('name',*fields) if k!='inherited_certificate_data_json'}
        result['expiry_date']=data['expiry_date'] if unit.tag_kind=='Reusable Container' else data['expiry_date'] or unit.get('expiry_date')
        result['inherited_certificate_fields']='; '.join(row['label']+': '+(str(row.get('value')) if row['value_scope']=='Shared Value'
            else ', '.join(str(report['value']) for report in row.get('reports',[]))) for row in data['fields'])
        return result
    if operation=='driver_list':
        from cfg_kanban.services.driver_routes import get_driver_trips
        value=get_driver_trips(None,page_length=100)
        value['trips']=[r for r in value['trips'] if r['company']==args['company'] and (r.get('driver')==actor['profile'].employee or any(x.get('employee')==actor['profile'].employee for x in r.get('assistant_drivers')or[]))]
        return value
    method,writing=OPERATIONS[operation];function=frappe.get_attr(BASE+method)
    clean=dict(args)
    if operation in DRIVER_OPERATIONS:
        from cfg_kanban.services import driver_bridge as driver
        trip=_driver(actor,args);driver_actor=driver._actor(trip,actor['profile'],actor['session'])
        if not driver_actor:identity.deny('Configure the Company Driver Route Permission Bridge before mobile pilot use')
        clean={k:v for k,v in clean.items()if k in inspect.signature(function).parameters}
        if BASE+method in driver.policy.OPERATIONS:
            driver._requirements(driver_actor,BASE+method,clean)
        else:
            # Native shared-pool allocation is the same exact delivery context,
            # with explicit intent checks for db_set/reservation writes as well.
            delivery=frappe.get_doc('CFG Kanban Delivery Session',args['delivery_session'])
            driver._intent_permission(driver_actor,'CFG Kanban Delivery Session','write'if writing else'read',delivery)
            if writing:
                driver._intent_permission(driver_actor,driver.policy.TRIP,'write',trip)
                driver._intent_permission(driver_actor,'CFG Kanban Delivery Allocation','create')
                driver._intent_permission(driver_actor,'CFG Kanban Dispatch Allocation','write')
                driver._intent_permission(driver_actor,'CFG Kanban Handling Unit','write')
        # Reuse the existing bridge transaction, native permissions, field masks,
        # assignment checks and delivery services. Mobile receipt adds device binding.
        with driver._private(driver_actor):
            clean={k:v for k,v in clean.items()if k in inspect.signature(function).parameters}
            if 'operator_session_token'in inspect.signature(function).parameters:clean['operator_session_token']=driver_actor['token']
            value=function(**clean)
            return driver._safe_result(driver_actor,value)
    if operation in LOGISTICS_OPERATIONS:
        from cfg_kanban.services import permission_bridge as bridge
        m,route=_manifest(actor,args['manifest_name']);setup,permissions=_logistics_setup(actor,m,route)
        if writing:
            _logistics_check(permissions,setup,m.doctype,'write',m)
            if m.dispatch_plan:
                _logistics_check(permissions,setup,'CFG Kanban Dispatch Plan','write',frappe.get_doc('CFG Kanban Dispatch Plan',m.dispatch_plan))
                _logistics_check(permissions,setup,'CFG Kanban Dispatch Allocation','write')
            if operation in ('manifest_scan','manifest_remove'):
                _logistics_check(permissions,setup,'CFG Kanban Handling Unit','write')
        if operation=='manifest_dispatch':
            target='Stock Entry'if m.manifest_type=='Internal Warehouse Transfer'else'Delivery Note'
            _logistics_check(permissions,setup,target,'create')
            _dispatch_inputs(permissions,target,clean.get('required_erp_inputs'))
            if m.auto_submit_internal_dispatch if target=='Stock Entry'else m.auto_submit_dispatch_dn:_logistics_check(permissions,setup,target,'submit')
        actor['logistics_permission']=permissions
        with private(actor,setup.execution_user):
            clean['operator_session_token']=None
            value=function(**clean)
            if operation=='manifest_read':
                fields=('name','state','logistics_route','source_company','source_warehouse','destination_warehouse','dispatch_document_status','can_dispatch','loading_confirmed_count','loading_required_count','dispatch_retry_available')
                from cfg_kanban.services.mobile_access import can_operate
                if not can_operate(actor['profile'],m.source_company,'Logistics'):value['can_dispatch']=False
                value={**{k:value.get(k)for k in fields},'lines':[{k:r.get(k)for k in ('name','handling_unit','item_code','batch_no','stock_uom','dispatch_qty','loading_confirmed','line_kind')}for r in value.get('lines')or[]]}
            if writing:return dict(manifest=m.name,recorded=True)
            return value
    if operation in ADHOC_OPERATIONS:clean.pop('company',None)
    if operation=='task_photo_upload':clean.pop('stage',None)
    clean['operator_session_token']=None
    value=function(**clean)
    if operation=='task_form':value['task']=_project(value['task'])
    if operation in ('task_start','task_progress','task_complete','task_verify','task_reject'):value=_project(value)
    return value


@frappe.whitelist(allow_guest=True,methods=['POST'])
def submit(operation,arguments,request_id):
    actor=identity.authenticate(touch=operation in WRITE)
    args=frappe.parse_json(arguments)if isinstance(arguments,str)else arguments
    company=authorize(actor,operation,args)
    if not isinstance(request_id,str)or not 16<=len(request_id)<=128:identity.deny('Keep the original mobile request identity')
    from cfg_kanban.services.permission_bridge_model import fingerprint
    key=fingerprint(dict(device=actor['device'].name,request=request_id))
    hashed=fingerprint(dict(operation=operation,arguments=args))
    frappe.db.sql('SELECT name FROM `tabCFG Kanban Mobile Device` WHERE name=%s FOR UPDATE',(actor['device'].name,))
    existing=frappe.db.get_value(identity.JOB,{'request_key':key},'name')
    if existing:
        job=frappe.get_doc(identity.JOB,existing)
        if job.request_hash!=hashed:identity.deny('This request identity belongs to different details')
        return _receipt(job)
    if operation in WRITE and frappe.db.exists(identity.JOB,{'device':actor['device'].name,'operation':['in',sorted(WRITE)],'state':['in',['Queued','Running','Needs Review']]}):
        identity.deny('Resolve the unfinished mobile submission before starting another write')
    from frappe.utils.password import encrypt
    job=identity.new(identity.JOB,device=actor['device'].name,employee=actor['profile'].employee,company=company,
        operation=operation,request_key=key,request_hash=hashed,encrypted_request=encrypt(frappe.as_json(args)),state='Queued',requested_on=now_datetime(),message='Waiting for the mobile worker')
    frappe.enqueue('cfg_kanban.services.mobile_operations.execute',queue='short',enqueue_after_commit=True,job=job.name)
    return _receipt(job)


def _receipt(job):return dict(job=job.name,state=job.state,message=job.message)


@frappe.whitelist(allow_guest=True,methods=['POST'])
def receipt(job):
    actor=identity.authenticate();row=frappe.get_doc(identity.JOB,job)
    if row.device!=actor['device'].name or row.employee!=actor['profile'].employee:identity.deny('This mobile receipt belongs to another device')
    from frappe.utils.password import decrypt
    args=frappe.parse_json(decrypt(row.encrypted_request));authorize(actor,row.operation,args,from_storage=True)
    result=_receipt(row)
    if row.state=='Completed':
        value=frappe.cache.get_value('cfg-mobile-result:'+row.name,expires=True)
        if row.operation in CUSTODY_OPERATIONS:
            # Native custody receipts/history can be rebuilt after result-cache
            # expiry. Never replay the business write just to reopen a result.
            from cfg_kanban.services.mobile_custody import current_result
            result['value']=current_result(actor,row.operation,args,row.request_key)
        elif value is None:result.update(expired=True,message='Recorded result expired. Check the current task/document before entering a new request.')
        else:
            current=None if isinstance(value,dict) and value.get('mobile_reviewed') else _result_scope(actor,row.operation,args)
            if current is not None and current!=frappe.cache.get_value('cfg-mobile-result-scope:'+row.name,expires=True):identity.deny('Driver permissions or route inputs changed; refresh the current workflow')
            result['value']=_current_result(actor,row.operation,value,args)
    return result


@frappe.whitelist(allow_guest=True,methods=['POST'])
def pending():
    actor=identity.authenticate()
    return frappe.get_all(identity.JOB,filters={'device':actor['device'].name,'state':['in',['Queued','Running','Needs Review']]},fields=['name','operation','state','message','requested_on'],order_by='creation desc',limit_page_length=20)


def execute(job):
    if getattr(frappe.local,'request',None)is not None:identity.deny('Private worker only')
    row=frappe.get_doc(identity.JOB,job,for_update=True)
    if row.state in TERMINAL:return _receipt(row)
    if row.state=='Running':
        row.state='Needs Review';row.message='Interrupted submission. Check the owning task/document receipt; never repeat stock posting blindly.';identity.save(row);frappe.db.commit();return _receipt(row)
    try:
        from frappe.utils.password import decrypt
        from cfg_kanban.services.permission_bridge_model import fingerprint
        actor=_actor(row.device,lock=True);args=frappe.parse_json(decrypt(row.encrypted_request));authorize(actor,row.operation,args,from_storage=True)
        if row.request_hash!=fingerprint(dict(operation=row.operation,arguments=args)):identity.deny('Mobile request integrity failed')
        row.state='Running';row.message='Checking the owning workflow';identity.save(row);frappe.db.commit()
        row=frappe.get_doc(identity.JOB,job,for_update=True);actor=_actor(row.device,lock=True);authorize(actor,row.operation,args,from_storage=True)
        with private(actor):value=_invoke(actor,row.operation,args,row.request_key)
        scope=_result_scope(actor,row.operation,args)
        if scope is not None:frappe.cache.set_value('cfg-mobile-result-scope:'+row.name,scope,expires_in_sec=RESULT_SECONDS)
        frappe.cache.set_value('cfg-mobile-result:'+row.name,value,expires_in_sec=RESULT_SECONDS)
        row.state='Completed';row.message='Workflow result recorded';row.finished_on=now_datetime();identity.save(row);frappe.db.commit()
    except Exception as error:
        diagnostic=frappe.get_traceback();frappe.db.rollback();row=frappe.get_doc(identity.JOB,job,for_update=True)
        row.state='Denied'if isinstance(error,frappe.PermissionError)else'Failed'if isinstance(error,(frappe.ValidationError,ValueError))else'Needs Review'
        row.message=str(error)[:500]if row.state in ('Denied','Failed')else'Outcome requires review. Check the existing task/document before retrying.'
        row.private_error=diagnostic;row.finished_on=now_datetime();identity.save(row);frappe.db.commit()
    return _receipt(row)


def protect_receiving(doc,method=None):
    """Denial-only fence, including controller-triggered writes inside mobile work."""
    actor=identity.ACTOR.get()
    if not actor:return
    if actor.get('receiving_scope') and doc.doctype in ('Purchase Receipt','Purchase Receipt Item','Purchase Receipt Item Supplied','Stock Entry'):
        from cfg_kanban.services.mobile_receiving import protect_document
        return protect_document(actor,doc,method)
    if doc.doctype in ('Purchase Receipt','Purchase Receipt Item','Purchase Receipt Item Supplied'):
        identity.deny('Stock receiving is disabled in Mobile Phase 1')
    if doc.doctype=='Stock Entry' and doc.get('purpose') in ('Material Receipt','Purchase Receipt','Manufacture','Repack','Stock Reconciliation'):
        identity.deny('Stock receipt posting is disabled in Mobile Phase 1')
    scope=actor.get('logistics_permission')
    if scope and doc.doctype in ('Stock Entry','Delivery Note'):
        from cfg_kanban.services.permission_bridge import check
        for right in (('create',)if doc.is_new()else('write',)):
            check(scope,doc.doctype,right,doc)
        if method=='before_submit':check(scope,doc.doctype,'submit',doc)
