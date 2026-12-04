"""Generic Action Run adapter for the mirrored-role bridge.

Posting runs only in a private worker. Queue arguments contain an audit Job ID,
never an operator QR/session token. Direct native ERP APIs are unchanged.
"""
import json

import frappe
from frappe.utils import cint, get_datetime, now_datetime
from cfg_kanban.services import permission_bridge as bridge
from cfg_kanban.services.permission_bridge_model import fingerprint

TERMINAL={'Completed','Denied','Failed','Needs Reconciliation'}


def _writer():
    from cfg_kanban.services import doctype_action_writer
    return doctype_action_writer


def _runs():
    from cfg_kanban.services import doctype_action_runs
    return doctype_action_runs


def requested(run):
    try:config=json.loads(run.mapping_snapshot or '{}').get('configuration') or {}
    except (ValueError,TypeError,AttributeError):
        bridge._deny('The pinned Action configuration is unreadable; reconcile this Run')
    return config.get('permission_mode')==bridge.MODE


def _update(job,values):
    job.db_set(values,update_modified=True);job.update(values)


def public_job(job):
    return dict(name=job.name,state=job.state,message=job.message or 'Queued for controlled ERP execution',
        target_name=job.target_name,target_docstatus=cint(job.target_docstatus))


def _result(run,job):
    return dict(ok=job.state not in ('Denied','Failed','Needs Reconciliation'),queued=job.state in ('Queued','Running'),
        bridge_job=public_job(job),run=_runs().public_run(run),state=run.state,message=job.message or 'Queued for controlled ERP execution',
        target_link=None)


def current_job(run):
    if not run.get('bridge_job'):return None
    job=frappe.get_doc(bridge.JOB,run.bridge_job)
    if job.action_run!=run.name:bridge._deny('Bridge Job does not belong to this Action Run')
    return job


def enqueue_action(run,source,profile,session,retry_token,operator_values=None,child_rows=None):
    actor=bridge.action_context(run,source,profile,session)
    writer=_writer();config=actor['configuration']
    bridge.assert_mapping(actor,'read')
    if run.state in writer.BLOCKED_RUN_STATES or run.state=='Posting':
        bridge._deny('Resolve this Action Run before preparing another bridge request')
    with bridge.use_context(actor):
        parent=writer._object(operator_values,'Parent operator values')
        children=writer._object(child_rows,'Child-table rows')
        payload,should_post=writer._build_payload(run,source,profile,config,parent,children,trigger_condition=config.get('trigger_condition'))
    if should_post:
        bridge.assert_mapping(actor,'write' if run.target_name else 'create')
        if config.get('posting_policy')=='Submit When Authorized':
            bridge.check(actor,run.target_doctype,'write',doc=actor['target'])
            bridge.check(actor,run.target_doctype,'submit',doc=actor['target'])
        candidate=(frappe.get_doc(run.target_doctype,run.target_name) if run.target_name else writer._new_target(run.target_doctype,payload,config))
        if not run.target_name:candidate.owner=session.terminal_user
        if frappe.get_meta(run.target_doctype).get_field('company') and not candidate.get('company'):
            candidate.company=actor['context']['company']
        actions=['read','write'] if run.target_name else ['read','create']
        if config.get('posting_policy')=='Submit When Authorized':actions+=['write','submit']
        for action in set(actions):
            bridge.check(actor,run.target_doctype,action,doc=candidate)
            if not frappe.has_permission(run.target_doctype,ptype=action,doc=candidate,user=actor['setup'].execution_user):
                bridge._deny('The private execution user lacks the required native '+action.title()+' permission')
    key=fingerprint(dict(kind='cfg-role-bridge-action-v1',run=run.name,actor=profile.employee,token=retry_token))
    inputs=fingerprint(dict(parent=parent,children=children))
    existing=frappe.db.get_value(bridge.JOB,{'request_key':key},'name')
    if existing:
        job=frappe.get_doc(bridge.JOB,existing)
        if job.input_hash!=inputs:bridge._deny('This posting request was already used with different input')
        return _result(run,job)
    active=current_job(run)
    if active and active.state in ('Queued','Running','Needs Reconciliation'):
        bridge._deny('The existing Bridge Job must finish or be reconciled before another request')
    if run.state in ('Submitted','Skipped by Condition') or (run.state=='Draft Created' and config.get('posting_policy')=='Save Draft'):
        if active:return _result(run,active)
        bridge._deny('The existing Action Run result is already terminal')
    writer._persist_payload(run,payload,profile.employee)
    snapshot=dict(payload=payload,should_post=bool(should_post),mapping_hash=run.mapping_hash)
    job=frappe.get_doc(dict(doctype=bridge.JOB,state='Queued',action_run=run.name,bridge=actor['setup'].name,
        company=source.company,operator_profile=profile.name,employee=profile.employee,operator_session=session.name,
        terminal_user=session.terminal_user,execution_user=actor['setup'].execution_user,request_key=key,input_hash=inputs,
        payload_hash=fingerprint(snapshot),authorization_hash=bridge.authorization_hash(actor),payload_json=json.dumps(snapshot,sort_keys=True,default=str),
        role_snapshot=json.dumps(actor['roles']),requested_on=now_datetime(),message='Queued for controlled ERP execution'))
    job.flags.cfg_bridge_job=True;job.insert(ignore_permissions=True)
    run.db_set('bridge_job',job.name,update_modified=False);run.bridge_job=job.name
    # A commit is owned by Frappe's request transaction. No worker can run before it.
    frappe.enqueue('cfg_kanban.services.permission_bridge_actions.execute_job',queue='short',
        enqueue_after_commit=True,job_name='cfg-role-bridge-'+job.name,bridge_job=job.name)
    return _result(run,job)


def _worker_actor(job,run):
    """Trust only this immutable Job's stored, freshly revalidated session binding."""
    from cfg_kanban.services import operator_auth
    session=frappe.get_doc('CFG Kanban Operator Session',job.operator_session)
    profile=frappe.get_doc('CFG Kanban Operator Profile',job.operator_profile)
    if (not session.active or session.development_proxy or not profile.active
            or session.operator_profile!=profile.name or session.employee!=profile.employee
            or profile.employee!=job.employee or session.terminal_user!=job.terminal_user
            or not session.expires_on or get_datetime(session.expires_on)<=now_datetime()):
        bridge._deny('The original operator session is no longer eligible for this request')
    if not frappe.db.get_value('User',job.terminal_user,'enabled'):
        bridge._deny('The terminal user is disabled')
    if frappe.db.get_value('Employee',job.employee,'status')!='Active':
        bridge._deny('The operator Employee is not active')
    operator_auth._require_terminal_user()
    runs=_runs();source=frappe.get_doc(run.source_doctype,run.source_name)
    if run.source_doctype==runs.DIRECT_CARD_DOCTYPE:
        runs._assert_direct_card_available(source,expected_profile=run.action_profile)
        action='task_start'
        if run.operator_employee!=profile.employee and not runs._is_action_supervisor(profile):
            bridge._deny('The Action Run is assigned to another operator')
    elif run.source_doctype=='CFG Kanban Task':
        runs._assert_task_access(source,profile,run=run)
        action=runs._SOURCE_ACTION.get(run.source_event)
        if source.status in ('Cancelled','Bypassed'):
            bridge._deny('The source Task is no longer executable')
    else:bridge._deny('Unsupported bridge source')
    if not action or not cint(profile.get(operator_auth.ACTION_FLAGS.get(action) or '')):
        bridge._deny('The operator no longer has the required source action authority')
    if not operator_auth_scope(profile,source):bridge._deny('The source operation or workstation is outside this operator scope')
    actor=bridge.action_context(run,source,profile,session)
    if actor['setup'].name!=job.bridge or actor['setup'].execution_user!=job.execution_user or source.company!=job.company:
        bridge._deny('Bridge execution configuration changed')
    if bridge.authorization_hash(actor)!=job.authorization_hash:
        bridge._deny('Mirrored permissions or configuration changed; review a fresh request')
    return actor


def operator_auth_scope(profile,source):
    for rows,key,field in ((profile.get('allowed_workstations') or [],'workstation','workstation'),(profile.get('allowed_operations') or [],'operation','operation')):
        allowed={r.get(field) for r in rows if r.get(field)}
        if allowed and source.get(key) and source.get(key) not in allowed:return False
    return True


def _advance(run,state,actor,token,**kwargs):
    return _runs().transition_run(run.name,state,actor['profile'],actor['session'],token,**kwargs)[0]


def execute_job(bridge_job):
    """Private worker entry point. Never whitelist or invoke under an HTTP request."""
    if getattr(frappe.local,'request',None) is not None:
        bridge._deny('Bridge posting is available only to the private worker')
    original_user=frappe.session.user
    job=frappe.get_doc(bridge.JOB,bridge_job)
    run=_runs().get_locked_run(job.action_run)
    job=frappe.get_doc(bridge.JOB,bridge_job,for_update=True)
    if job.state in TERMINAL:return public_job(job)
    if job.state=='Running':
        _update(job,dict(state='Needs Reconciliation',message='An interrupted execution requires Supervisor reconciliation',finished_on=now_datetime()))
        frappe.db.commit();return public_job(job)
    actor=None;target=None;savepoint=None;prior_target=None
    try:
        frappe.set_user(job.terminal_user)
        if run.bridge_job!=job.name:bridge._deny('The Action Run is bound to a different Bridge Job')
        if run.state in _writer().BLOCKED_RUN_STATES or run.state in ('Posting','Submitted','Skipped by Condition'):
            bridge._deny('The Action Run is no longer eligible for this queued request')
        actor=_worker_actor(job,run)
        if run.target_name:
            before=frappe.get_doc(run.target_doctype,run.target_name)
            prior_target=(before.name,cint(before.docstatus),str(before.get('modified') or ''))
        snapshot=json.loads(job.payload_json)
        if fingerprint(snapshot)!=job.payload_hash or snapshot.get('mapping_hash')!=run.mapping_hash:
            bridge._deny('The prepared request failed its integrity check')
        writer=_writer();payload=snapshot['payload'];config=actor['configuration']
        bridge.assert_mapping(actor,'read')
        if snapshot['should_post']:
            bridge.assert_mapping(actor,'write' if run.target_name else 'create')
            if config.get('posting_policy')=='Submit When Authorized':
                bridge.check(actor,run.target_doctype,'write',doc=actor['target'])
                bridge.check(actor,run.target_doctype,'submit',doc=actor['target'])
        _update(job,dict(state='Running',started_on=now_datetime(),message='Controlled ERP execution in progress'))
        if snapshot['should_post']:run=writer._advance_to_posting(run,actor['profile'],actor['session'],job.request_key)
        frappe.db.commit()  # Durable uncertainty fence before any target callback.
        # Reacquire the run first, then Job, and hold both across target posting.
        # A duplicate worker either waits for the committed result or fences an
        # interrupted request; it can never enter target creation concurrently.
        run=_runs().get_locked_run(job.action_run)
        job=frappe.get_doc(bridge.JOB,bridge_job,for_update=True)
        if job.state!='Running':return public_job(job)
        # Revalidate after the durable fence: a revoked role/session must not
        # survive the commit boundary simply because it passed preflight.
        actor=_worker_actor(job,run)
        savepoint='cfg_bridge_'+fingerprint(job.name)[:16];frappe.db.savepoint(savepoint)
        frappe.set_user(job.execution_user)
        with bridge.use_context(actor):
            if not snapshot['should_post']:
                run=_advance(run,'Skipped by Condition',actor,job.request_key+'-skip')
            else:
                if run.target_name:
                    target=frappe.get_doc(run.target_doctype,run.target_name,for_update=True)
                    if target.docstatus!=0:bridge._deny('The linked target is no longer the expected Draft')
                    writer._update_existing_draft(target,payload,config)
                else:
                    target=writer._new_target(run.target_doctype,payload,config)
                    target.owner=job.terminal_user
                    if frappe.get_meta(run.target_doctype).get_field('company') and not target.get('company'):
                        target.company=actor['context']['company']
                    writer._bridge_target_permission(target,'create')
                    writer._assert_create_permission(run.target_doctype)
                    target.insert()  # Normal ERP permissions, validation and hooks.
                bridge.check(actor,run.target_doctype,'read',doc=target)
                writer._link_target(run,target)
                if run.state=='Posting':run=_advance(run,'Draft Created',actor,job.request_key+'-draft',values={'target_docstatus':target.docstatus})
                if config.get('posting_policy')=='Submit When Authorized':
                    bridge.check(actor,run.target_doctype,'submit',doc=target)
                    target.check_permission('submit');target.submit()
                    bridge.check(actor,run.target_doctype,'read',doc=target)
                    writer._link_target(run,target)
                    run=_advance(run,'Submitted',actor,job.request_key+'-submit',values={'target_docstatus':target.docstatus,'posted_at':now_datetime()})
            gate=writer._release_gate_or_reconcile(run,actor['profile'],actor['session'],job.request_key+'-gate')
        _runs().record_run_attempt(run,'Post','Succeeded',actor['profile'],actor['session'],job.request_key,
            previous_state='Posting',result_state=run.state)
        state='Needs Reconciliation' if gate else 'Completed'
        _update(job,dict(state=state,message=('Target recorded; source gate requires Supervisor reconciliation' if gate else 'Controlled document result recorded'),
            target_name=run.target_name,target_docstatus=cint(run.target_docstatus),finished_on=now_datetime()))
        frappe.db.commit()
    except Exception as error:
        private=frappe.get_traceback()
        if savepoint:frappe.db.rollback(save_point=savepoint)
        else:frappe.db.rollback()
        run=_runs().get_locked_run(job.action_run)
        job=frappe.get_doc(bridge.JOB,bridge_job,for_update=True)
        if job.state in TERMINAL:return public_job(job)
        uncertain=bool(target and target.name and frappe.db.exists(run.target_doctype,target.name))
        if uncertain and prior_target:
            existing=frappe.get_doc(run.target_doctype,target.name)
            uncertain=(existing.name,cint(existing.docstatus),str(existing.get('modified') or ''))!=prior_target
        state='Needs Reconciliation' if uncertain else 'Denied' if isinstance(error,frappe.PermissionError) else 'Failed'
        message=('Execution outcome requires Supervisor reconciliation' if uncertain else
            'Permission or source scope changed; review the request before retrying' if state=='Denied' else
            'ERP validation failed; ask an authorized supervisor to inspect this Bridge Job')
        if actor and run.state=='Posting':
            _advance(run,'Needs Reconciliation' if uncertain else 'Failed',actor,job.request_key+'-failure',error_code=state,error_message=message)
        _update(job,dict(state=state,message=message,private_error=private,finished_on=now_datetime(),
            target_name=target.name if uncertain else job.get('target_name')))
        frappe.db.commit()
    finally:
        frappe.set_user(original_user)
    return public_job(job)


def form_context(run,source,profile,session):
    actor=bridge.action_context(run,source,profile,session)
    bridge.assert_mapping(actor,'read')
    job=current_job(run)
    return actor,dict(mode=bridge.MODE,roles=[r for r in actor['roles'] if r not in ('All','Desk User')],job=public_job(job) if job else None)


def bound_target_read(run,target,profile,session):
    source=frappe.get_doc(run.source_doctype,run.source_name)
    actor=bridge.action_context(run,source,profile,session)
    bridge.check(actor,target.doctype,'read',doc=target)
    if target.name!=run.target_name or target.doctype!=run.target_doctype:
        bridge._deny('Target does not belong to this Action Run')
    if not frappe.has_permission(target.doctype,ptype='read',doc=target,user=actor['setup'].execution_user):
        bridge._deny('The execution user cannot read the linked target')


def link_options(run,source,profile,session,fieldname,table_field=None,text='',start=0):
    """Only mapped operator Link inputs; minimal names, never full ERP documents."""
    actor=bridge.action_context(run,source,profile,session);config=actor['configuration']
    if len(str(text))>140 or any(ord(c)<32 for c in str(text)):
        bridge._deny('Enter a valid Link search')
    if table_field:
        mapping=next((r for r in config.get('columns') or [] if r.get('table_fieldname')==table_field and r.get('fieldname')==fieldname),None)
        table=frappe.get_meta(run.target_doctype).get_field(table_field)
        if not table:bridge._deny('Unmapped child table')
        field=frappe.get_meta(table.options).get_field(fieldname)
    else:
        mapping=next((r for r in config.get('parent') or [] if r.get('fieldname')==fieldname),None)
        field=frappe.get_meta(run.target_doctype).get_field(fieldname)
    if not mapping or mapping.get('source_type')!='Operator Input' or not cint(mapping.get('show_to_operator',1)) or cint(mapping.get('read_only')) or not field or field.fieldtype!='Link':
        bridge._deny('This is not a selectable mapped Link field')
    bridge.assert_mapping(actor,'read')
    doctype=field.options
    from cfg_kanban.services.doctype_actions import HARD_DENIED_TARGETS,HARD_DENIED_MODULES
    meta=frappe.get_meta(doctype)
    if doctype=='Company':
        return [[actor['context']['company']]] if str(text).lower() in actor['context']['company'].lower() else []
    if doctype in HARD_DENIED_TARGETS or meta.module in HARD_DENIED_MODULES:
        bridge._deny('This Link target is not exposed by the generic bridge')
    bridge.check(actor,doctype,'read')
    from cfg_kanban.services.display_read_access import readable_rows
    filters={'name':['like','%'+str(text)+'%']}
    if meta.get_field('company'):filters['company']=actor['context']['company']
    rows=readable_rows(doctype,user=actor['setup'].execution_user,fields=['name'],filters=filters,limit_page_length=100)
    names=[]
    for row in rows:
        if bridge.link_readable(actor,doctype,row.name):names.append([row.name])
    offset=max(0,cint(start))
    return names[offset:offset+20]


def assert_recovery_access(run,profile,session,resolution=None):
    source=frappe.get_doc(run.source_doctype,run.source_name)
    bridge.action_context(run,source,profile,session)
    job=current_job(run)
    if resolution=='Return to Form' and job and job.get('target_name') and not run.target_name:
        bridge._deny('This Bridge Job may have created a target; investigate its identity before retrying')


def recovered(run,profile,session,result,reason):
    if not result.get('ok'):return result
    job=current_job(run)
    if not job:return result
    if job.state not in ('Queued','Running','Needs Reconciliation'):return result
    terminal=run.state in ('Submitted','Skipped by Condition')
    if run.state=='Draft Created':
        config=bridge.configuration(run) or {}
        terminal=config.get('posting_policy')=='Save Draft'
    _update(job,dict(state='Completed' if terminal else 'Failed',
        target_name=run.target_name,target_docstatus=cint(run.target_docstatus),
        message='Supervisor reconciliation recorded for the existing Action Run',finished_on=now_datetime(),
        reconciled_by=profile.employee,reconciled_user=session.terminal_user,reconciled_on=now_datetime(),reconciliation_reason=reason))
    result['target_link']=None
    return result
