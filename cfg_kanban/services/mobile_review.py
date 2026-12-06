"""Office-only resolution of uncertain mobile receipts. Never replays business work."""
import json

import frappe
from frappe.utils import cint, now_datetime
from cfg_kanban.services import mobile_identity as identity
from cfg_kanban.services.permission_bridge_model import fingerprint


def _job(name):
    frappe.only_for('System Manager')
    row=frappe.get_doc(identity.JOB,name,for_update=True)
    device=frappe.get_doc(identity.DEVICE,row.device)
    identity._manager(identity._companies(device))
    row.check_permission('read')
    return row


def facts(row):
    from frappe.utils.password import decrypt
    args=frappe.parse_json(decrypt(row.encrypted_request))
    result=dict(operation=row.operation,employee=row.employee,company=row.company,requested_on=str(row.requested_on),sources=[],pending_posting=False)
    commands=set()
    def document(doctype,name,fields):
        doc=frappe.get_doc(doctype,name,for_update=True);doc.check_permission('read')
        result['sources'].append(dict(doctype=doctype,name=doc.name,**{key:str(doc.get(key)or'')for key in fields}))
        return doc
    if row.operation.startswith('adhoc_'):
        name=args.get('task_name')
        if row.operation=='adhoc_save' and not name:
            from cfg_kanban.services.idempotency import canonical_key
            key=canonical_key('adhoc-launch',args['card_name'],row.employee,args['event_token'])
            name=frappe.db.get_value('CFG Kanban Task',{'generation_key':key},'name')
        if name:
            task=document('CFG Kanban Task',name,('status','adhoc_card','assigned_employee','adhoc_created_by','adhoc_published_by','adhoc_published_on','modified'))
            result['matching_adhoc_assignment']=row.operation=='adhoc_save' or bool(task.adhoc_published_on)
    elif row.operation.startswith('task_') and args.get('task_name'):
        task=document('CFG Kanban Task',args['task_name'],('status','assigned_employee','started_by','started_on','completed_by','completed_on','progress_count','last_progress_by','last_progress_on'))
        if row.operation=='task_progress' and task.adhoc_card:
            from cfg_kanban.services.idempotency import canonical_key
            key=canonical_key('adhoc-progress',task.name,row.employee,args.get('event_token'))
            result['matching_progress_update']=any(r.report_key==key for r in task.adhoc_updates)
    elif row.operation.startswith('receive_transfer'):
        manifest=document('CFG Kanban Movement Manifest',args['manifest_name'],('state','destination_company','destination_warehouse','receipt_stock_entry','receipt_purchase_receipt','receipt_command'))
        if manifest.receipt_command:commands.add(manifest.receipt_command)
        result['receipt_scans']=[dict(line=r.name,handling_unit=r.handling_unit,
            scanned=bool(r.receipt_scanned),employee=r.receipt_scanned_by,scanned_on=str(r.receipt_scanned_on or '')) for r in manifest.lines]
        for doctype,name in [('Stock Entry',manifest.receipt_stock_entry),('Purchase Receipt',manifest.receipt_purchase_receipt)]:
            if name:
                document(doctype,name,('docstatus',))
                result['native_receiving_receipt']=True
        if row.operation=='receive_transfer_scan':
            result['source_note']='Check Manifest receipt-scanned rows and its Receipt Tag Scanned audit before resolving this scan; this review never repeats the scan.'
    elif row.operation.startswith('receive_supplier') and args.get('cycle_name'):
        from cfg_kanban.services.idempotency import canonical_key
        cycle=document('CFG Kanban Cycle',args['cycle_name'],('purchase_order','purchase_order_item','latest_purchase_receipt','received_qty','purchase_status'))
        if cycle.purchase_order:document('Purchase Order',cycle.purchase_order,('docstatus','status','modified'))
        if cycle.latest_purchase_receipt:document('Purchase Receipt',cycle.latest_purchase_receipt,('docstatus',))
        key=canonical_key('purchase-receipt',cycle.name,row.request_key)
        command=frappe.db.get_value('CFG ERP Command',{'idempotency_key':key},'name')
        if command:
            commands.add(command)
            doc=frappe.get_doc('CFG ERP Command',command)
            if doc.target_document:
                document('Purchase Receipt',doc.target_document,('docstatus',))
                result['native_receiving_receipt']=True
    elif row.operation.startswith('manifest_'):
        manifest=document('CFG Kanban Movement Manifest',args['manifest_name'],('state','source_warehouse','destination_warehouse','dispatch_stock_entry','dispatch_delivery_note','dispatch_command'))
        if manifest.dispatch_command:commands.add(manifest.dispatch_command)
        for doctype,name in [('Stock Entry',manifest.dispatch_stock_entry),('Delivery Note',manifest.dispatch_delivery_note)]:
            if name:document(doctype,name,('docstatus',))
    elif row.operation.startswith('driver_'):
        trip=document('CFG Kanban Delivery Trip',args['trip_name'],('state','driver_route_state','driver_active_stop_key','driver_route_revision'))
        for link in trip.dispatch_plans:
            if args.get('stop_key') and link.stop_key!=args['stop_key']:continue
            plan=document('CFG Kanban Dispatch Plan',link.dispatch_plan,('state','fulfilment_status','delivery_session','delivery_note'))
            if plan.delivery_session:
                session=document('CFG Kanban Delivery Session',plan.delivery_session,('state','delivery_note','delivery_proof','delivery_command'))
                if session.delivery_command:commands.add(session.delivery_command)
        if trip.open_route_plan:
            for s in frappe.get_all('CFG Kanban Delivery Session',filters={'dispatch_plan':trip.open_route_plan},fields=['name','delivery_command']):
                document('CFG Kanban Delivery Session',s.name,('state','delivery_note','delivery_proof','delivery_command'))
                if s.delivery_command:commands.add(s.delivery_command)
        if row.operation=='driver_action':
            from cfg_kanban.services import driver_route_actions as driver
            request=driver._request(args['trip_name'],args['action'],args.get('stop_key'),args.get('dispatch_plan'),args.get('payload'),args.get('expected_revision'),args.get('scope_hash'))
            receipt=driver._receipt(driver._key(trip,row.employee,args['event_token']),request)
            result['native_driver_receipt']=receipt.get('status')if receipt else'No receipt found'
    for name in sorted(commands):
        command=document('CFG ERP Command',name,('status','command_type','target_doctype'))
        if command.status in ('Pending','Running'):result['pending_posting']=True
    if not result['sources']:result['source_note']='No business write is exposed for this operation. Inspect the private diagnostic before closing this receipt.'
    return result


@frappe.whitelist(methods=['POST'])
def queue():
    frappe.only_for('System Manager')
    rows=frappe.get_list(identity.JOB,filters={'state':'Needs Review'},fields=['name','employee','company','operation','requested_on'],order_by='creation asc',limit_page_length=50)
    result=[]
    for row in rows:
        try:_job(row.name)
        except frappe.PermissionError:continue
        result.append(row)
    return result


@frappe.whitelist(methods=['POST'])
def inspect_operation(job):
    row=_job(job)
    if row.state!='Needs Review':frappe.throw('This operation does not require office review')
    source=facts(row);key=fingerprint(dict(job=row.name,user=frappe.session.user,facts=source))
    frappe.cache.set_value('cfg-mobile-review:'+key,dict(job=row.name,user=frappe.session.user),expires_in_sec=600)
    return dict(job=row.name,inspection=key,facts=source)


@frappe.whitelist(methods=['POST'])
def resolve(job,inspection,outcome,reason,reviewed=False):
    row=_job(job)
    if row.state!='Needs Review':return dict(state=row.state)
    previous=frappe.cache.get_value('cfg-mobile-review:'+str(inspection),expires=True)
    source=facts(row)
    expected=fingerprint(dict(job=row.name,user=frappe.session.user,facts=source))
    if not previous or previous.get('job')!=row.name or previous.get('user')!=frappe.session.user or inspection!=expected:frappe.throw('Source records changed or review expired; inspect them again')
    if source['pending_posting']:frappe.throw('Finish the pending ERP posting through its existing workflow before closing this review')
    if outcome=='Not Recorded' and (source.get('matching_progress_update') or source.get('matching_adhoc_assignment') or source.get('native_receiving_receipt') or source.get('native_driver_receipt')=='Recorded'):
        frappe.throw('An immutable native receipt already exists; retain the recorded outcome')
    if outcome not in ('Recorded','Not Recorded') or not cint(reviewed) or not str(reason or '').strip():frappe.throw('Select the reviewed outcome, confirm source inspection and record a reason')
    row.update(dict(state='Completed'if outcome=='Recorded'else'Failed',finished_on=now_datetime(),reviewed_by=frappe.session.user,reviewed_on=now_datetime(),review_outcome=outcome,review_reason=reason,
        message='Office confirmed existing work; reload the current workflow.'if outcome=='Recorded'else'Office found no completed result. Review the current workflow before entering a new request.'))
    if outcome=='Recorded':frappe.cache.set_value('cfg-mobile-result:'+row.name,dict(mobile_reviewed=True),expires_in_sec=300)
    identity.save(row)
    return dict(state=row.state)
