"""Narrow mobile supervisor adapter over the existing Ad Hoc Task services.

The paired identity supplies no new authority. Native Card, team, snapshot,
publication, media and capacity checks stay authoritative.
"""
import json

import frappe
from frappe.utils import cint
from cfg_kanban.services import adhoc_tasks as tasks, mobile_access


def can_launch(profile, company):
    return bool(profile.kanban_role == 'Supervisor' and cint(profile.get('can_start'))
        and mobile_access.can_operate(profile, company, 'My Tasks'))


def authorize(actor, operation, args):
    from cfg_kanban.services import mobile_operations as mobile
    company=args.get('company')
    mobile._company(actor,company)
    if 'My Tasks' not in mobile.panels(actor,company) or not can_launch(actor['profile'],company):
        tasks.deny('Ad Hoc launch requires an authorised Supervisor with Start permission and mobile My Tasks Operate')
    task=None;card_name=args.get('card_name')
    if args.get('task_name'):
        task=mobile._task(actor,args['task_name'],detail=True)
        if not task.adhoc_card or task.company!=company or not tasks.supervisor(task,actor['profile']):
            tasks.deny('This Ad Hoc assignment is outside the mobile supervisor scope')
        if card_name and task.adhoc_card!=card_name:tasks.deny('This draft belongs to another Ad Hoc Card')
        card_name=task.adhoc_card
    if card_name:
        card=tasks._card(card_name,actor['profile'])
        if card.company!=company:tasks.deny('This Ad Hoc Card belongs to another Company')
    elif operation!='adhoc_context':tasks.deny('Choose an authorised Ad Hoc Task Card')
    if operation=='adhoc_photo_upload':
        if not task or task.status!=tasks.DRAFT or args.get('stage')!='instruction':
            tasks.deny('Instruction photos require an authorised unpublished Ad Hoc draft')
    return company


def instruction(actor, task):
    authorize(actor,'adhoc_draft',dict(company=task.company,task_name=task.name))
    if task.status!=tasks.DRAFT:tasks.deny('Instruction voice requires an authorised unpublished Ad Hoc draft')


def context(actor,args):
    data=tasks.launch_context(None,args.get('card_name'))
    data['cards']=[row for row in data['cards'] if row['company']==args['company']]
    data['drafts']=[]
    rows=frappe.get_all(tasks.TASK,filters={'company':args['company'],'status':tasks.DRAFT,
        'adhoc_card':['is','set']},fields=['name','task_name','adhoc_card','assigned_employee','adhoc_owner_name','due_on','modified'],
        order_by='modified desc,name asc',limit_page_length=100)
    for row in rows:
        if args.get('card_name') and row.adhoc_card!=args['card_name']:continue
        try:authorize(actor,'adhoc_draft',dict(company=args['company'],task_name=row.name))
        except frappe.PermissionError:continue
        data['drafts'].append({key:row.get(key)for key in ('name','task_name','adhoc_card','assigned_employee','adhoc_owner_name','due_on','modified')})
    return data


def draft(actor,args):
    data=tasks.get_assignment(args['task_name'],None);task=data['task']
    if task['status']!=tasks.DRAFT:return dict(task=dict(name=task['name'],status=task['status']),media=[])
    fields=('name','task_name','company','status','adhoc_card','assigned_employee','assigned_supervisor','adhoc_owner_name','responsible_role',
        'due_on','priority','adhoc_brief','adhoc_prerequisites','adhoc_safety','adhoc_handover','adhoc_reporting_preset','modified')
    result={key:task.get(key)for key in fields}
    result['adhoc_helpers']=[dict(employee=r.get('employee'),employee_name=r.get('employee_name'))for r in task.get('adhoc_helpers')or[]]
    policy=json.loads(task.get('adhoc_snapshot')or'{}')
    return dict(task=result,media=data['media'],policy={key:policy.get(key)for key in
        ('adhoc_instruction_photos','adhoc_photo_max_mb','adhoc_voice_enabled','adhoc_voice_seconds','adhoc_voice_max_mb')})


def current_context(actor,args,value):
    """Cached selectors never keep a Card or private draft after scope changes."""
    cards=[];drafts=[]
    for row in value.get('cards',[]):
        try:authorize(actor,'adhoc_context',dict(company=args['company'],card_name=row['name']))
        except frappe.PermissionError:continue
        cards.append(row)
    for row in value.get('drafts',[]):
        try:authorize(actor,'adhoc_draft',dict(company=args['company'],task_name=row['name']))
        except frappe.PermissionError:continue
        drafts.append(row)
    return dict(value,cards=cards,drafts=drafts)
