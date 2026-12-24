"""Supervisor disposition for material that was never produced.

No stock quantities or native loss fields are rewritten. Native Draft Job Card
save/submit and Work Order Close run in a fixed, audited private worker. Final
Card release is possible only after the ordinary ERP settlement and QC gates.
"""
import json
import secrets
from contextlib import contextmanager
from contextvars import ContextVar

import frappe
from frappe.utils import cint, flt, now_datetime
from cfg_kanban.services import production_short_close_model as rules
from cfg_kanban.services import supervisor_bridge as bridge
from cfg_kanban.services.permission_bridge_model import fingerprint

DOCTYPE = 'CFG Kanban Production Short Close'
MUTATION = ContextVar('cfg_short_close_mutation', default=None)
CLOSING = ContextVar('cfg_short_close_closing', default=None)
EPS = rules.EPSILON


def _fail(message):
    frappe.throw(message)


def _enabled():
    if not cint(frappe.get_single('CFG Kanban Settings').get('enable_production_short_close')):
        _fail('Enable Supervisor-controlled Unproduced Short Close in CFG Kanban Settings first')


def _owner(cycle_name, lock=False):
    cycle = frappe.get_doc('CFG Kanban Cycle', cycle_name)
    order = frappe.get_doc('Work Order', cycle.work_order, for_update=lock)
    # Always operate on the owner Cycle, never a reusable operation allocation.
    if order.get('cfg_kanban_cycle') != cycle.name:
        cycle = frappe.get_doc('CFG Kanban Cycle', order.cfg_kanban_cycle)
    if lock:
        cycle = frappe.get_doc('CFG Kanban Cycle', cycle.name, for_update=True)
        if cycle.kanban_card:
            frappe.get_doc('CFG Kanban Card', cycle.kanban_card, for_update=True)
    master = frappe.get_doc('CFG Kanban Master', cycle.kanban_master)
    if (master.control_type != 'Production' or cycle.work_order != order.name
            or master.company != order.company or master.item_code != order.production_item
            or cycle.item_code != order.production_item or not order.get('cfg_kanban_controlled')):
        _fail('Use the exact Kanban-controlled Production Work Order and its owning Cycle')
    return cycle, order, master


def _jobs(order, lock=False):
    names = frappe.get_all('Job Card', filters={'work_order': order.name, 'docstatus': ['<', 2]},
        pluck='name', order_by='name')
    return [frappe.get_doc('Job Card', name, for_update=lock) for name in names]


def _rights(profile, session, cycle, order, master, jobs):
    bridge._identity(profile, session)
    if not cint(profile.can_override):
        bridge._deny('Supervisor Override authority is required for production short close')
    bridge._scope(profile, dict(responsibility=master.get('responsible_role')))
    for job in jobs:
        bridge._scope(profile, dict(operation=job.operation, workstation=job.workstation), strict=True)
    checks = [(master, 'read'), (cycle, 'read'), (cycle, 'write'), (order, 'read'), (order, 'write')]
    for job in jobs:
        checks += [(job, 'read'), (job, 'write'), (job, 'submit')]
    if (bridge._company_allowed(order.company, session.terminal_user, 'Work Order')
            and all(frappe.has_permission(d.doctype, p, doc=d, user=session.terminal_user) for d, p in checks)
            and all(frappe.has_permission(DOCTYPE, p, user=session.terminal_user) for p in ('read','write','create'))):
        return dict(mode='Native ERP Permissions', execution_user=session.terminal_user,
            profile=profile, session=session, roles=sorted(frappe.get_roles(session.terminal_user)))
    actor = bridge._actor(profile, session, cycle)
    if not cint(actor['setup'].get('allow_production_short_close')):
        bridge._deny('Enable Production Short Close on this Company Permission Bridge')
    for doc, permission in checks:
        bridge.require(actor, doc.doctype, permission, doc)
    for permission in ('read', 'write', 'create'):
        bridge.require(actor, DOCTYPE, permission)
    actor['action'] = 'Production Short Close'
    actor['mode'] = 'Mirrored ERP Roles'
    actor['execution_user'] = actor['setup'].execution_user
    return actor


def _auth(cycle_name, token, interactive=False, lock=False):
    _enabled()
    profile, session = bridge._operator(token, interactive=interactive)
    cycle, order, master = _owner(cycle_name, lock)
    jobs = _jobs(order, lock)
    return cycle, order, master, jobs, _rights(profile, session, cycle, order, master, jobs)


def _live(order):
    name = frappe.db.get_value(DOCTYPE, {'active_work_order': order.name}, 'name')
    return frappe.get_doc(DOCTYPE, name) if name else None


def _snapshot(cycle, order, jobs):
    return dict(work_order=order.name, company=order.company, cycle=cycle.name,
        policy={k:order.get(k) for k in ('bom_no','skip_transfer','transfer_material_against','wip_warehouse','fg_warehouse')},
        materials=[{k:r.get(k) for k in ('name','item_code','required_qty','operation','source_warehouse')} for r in order.required_items],
        planned_qty=flt(order.qty), item=order.production_item,
        jobs=[dict(name=j.name, operation=j.operation, operation_id=j.operation_id,
            workstation=j.workstation, docstatus=cint(j.docstatus), target=flt(j.for_quantity),
            good=flt(j.total_completed_qty), loss=flt(j.process_loss_qty),
            timing=fingerprint([{k:r.get(k) for k in ('name','employee','from_time','to_time','completed_qty','time_in_mins','cfg_kanban_progress')} for r in j.time_logs]),
            items=[{k:r.get(k) for k in ('name','item_code','required_qty','source_warehouse','uom')} for r in j.items]) for j in jobs])


def _facts(cycle, order, master, jobs, after_replan=False):
    blockers = []
    if cint(order.docstatus) != 1 or order.status in ('Completed', 'Closed', 'Stopped', 'Cancelled'):
        blockers.append('Work Order must be submitted and active')
    if cycle.status in ('Completed', 'Cancelled', 'Blocked', 'Hold'):
        blockers.append('Production Cycle must be open and not on hold')
    if abs(flt(cycle.effective_cycle_qty or cycle.planned_qty)-flt(order.qty)) > EPS:
        blockers.append('The owning Cycle quantity and original Work Order target must match')
    card = frappe.get_doc('CFG Kanban Card', cycle.kanban_card) if cycle.kanban_card else None
    if not card or card.card_type not in ('Physical Unit Card','Physical Batch Card') or card.active_cycle != cycle.name or card.kanban_master != master.name or card.blocked:
        blockers.append('Use the open, unblocked physical Production Card still assigned to this Cycle')
    if not jobs or not order.operations:
        blockers.append('This package requires an operation-based Work Order with recorded Job Cards')
    if flt(order.produced_qty) > EPS and not after_replan:
        blockers.append('This first short-close package requires no previous Manufacture receipt; use controlled review for partially received Work Orders')
    if flt(order.get('process_loss_qty')) > EPS:
        blockers.append('Recorded Work Order process loss requires a separate loss disposition')
    item = frappe.get_cached_doc('Item', order.production_item)
    if item.stock_uom != cycle.stock_uom or master.stock_uom != cycle.stock_uom:
        blockers.append('Work Order, Item and Cycle stock UOM must match')
    if item.has_serial_no:
        blockers.append('Serial-controlled finished output requires a separate short-close adapter')
    if order.get('sales_order') or order.get('cfg_sales_order') or cycle.get('sales_order') or order.get('production_plan'):
        blockers.append('Sales Order / Production Plan demand requires its own authorized demand disposition')
    from cfg_kanban.services.production_cancellation import assert_cycle_not_under_cancellation
    assert_cycle_not_under_cancellation(cycle.name)
    final = sorted(order.operations, key=lambda r: r.idx)[-1] if order.operations else None
    if final:
        final_jobs = [j for j in jobs if j.operation_id == final.name]
        # Exact operation-row identity is mandatory; a repeated operation is never guessed.
        if not final_jobs:
            blockers.append('Final Job Cards must identify the exact Work Order operation row')
    else:
        final_jobs = []
    good = sum(flt(j.total_completed_qty) for j in final_jobs)
    for operation in order.operations:
        stage_good = sum(flt(j.total_completed_qty) for j in jobs if j.operation_id == operation.name)
        if abs(stage_good-good) > EPS:
            blockers.append(operation.operation + ': intermediate output differs from final good quantity; reconcile remaining WIP before short close')
    for j in jobs:
        done, target = flt(j.total_completed_qty), flt(j.for_quantity)
        if j.is_corrective_job_card or j.scrap_items:
            blockers.append(j.name + ': corrective / scrap work needs a separate disposition')
        if any(not r.to_time for r in j.time_logs):
            blockers.append(j.name + ': stop the open timer before requesting short close')
        if not j.time_logs or abs(sum(flt(r.get('completed_qty')) for r in j.time_logs)-done) > EPS:
            blockers.append(j.name + ': completed quantity needs matching native time-log evidence')
        if done <= EPS or done > target + EPS:
            blockers.append(j.name + ': reconcile unstarted or overproduced Job Card quantities first')
        if done >= target-EPS and flt(j.process_loss_qty) > EPS:
            blockers.append(j.name + ': a full Job Card with process loss needs separate controlled review')
        if cint(j.docstatus) == 1 and (j.status != 'Completed' or abs(done-target) > EPS or flt(j.process_loss_qty) > EPS):
            blockers.append(j.name + ': submitted Job Card is not loss-free and fully completed')
        if cint(j.docstatus) == 0 and done < target-EPS:
            linked = frappe.db.sql('''select distinct se.name from `tabStock Entry` se
                left join `tabStock Entry Detail` sed on sed.parent=se.name
                where se.docstatus<2 and (se.job_card=%s or se.cfg_kanban_job_card=%s
                or sed.job_card_item in (select name from `tabJob Card Item` where parent=%s))
                limit 1''', (j.name, j.name, j.name))
            if linked or flt(j.transferred_qty) or flt(j.requested_qty):
                blockers.append(j.name + ': native or Kanban material transfer/Stock Entry exists; controlled material recovery is required before Draft replanning')
    rejects = frappe.get_all('CFG Kanban Process Execution', filters={'job_card': ['in', [j.name for j in jobs] or ['__none__']], 'reject_qty': ['>', 0]}, pluck='name')
    if rejects:
        blockers.append('Recorded rejects are not unproduced quantity: ' + ', '.join(rejects))
    drafts = frappe.get_all('Stock Entry', filters={'work_order':order.name,'docstatus':0}, pluck='name')
    if drafts:
        blockers.append('Resolve existing ERP Stock Entry Drafts before this action: '+', '.join(drafts))
    pending = frappe.get_all('CFG ERP Command', filters={'kanban_cycle':cycle.name,
        'status':['in',['Pending','Running']]}, pluck='name')
    if pending:
        blockers.append('Wait for pending ERP Commands to finish: '+', '.join(pending))
    runs = frappe.get_all('CFG Kanban Operation Material Run', filters={'work_order':order.name,'status':'Open'}, pluck='name')
    if runs:
        blockers.append('Close or recover the unused open Material Runs first: '+', '.join(runs))
    from cfg_kanban.services.operation_hoppers import assert_no_open_hoppers
    assert_no_open_hoppers(order.name)
    open_allocations = frappe.get_all('CFG Kanban Runtime Allocation', filters={'work_order': order.name,
        'status': ['not in', ['Completed', 'Cancelled']]}, pluck='name')
    if open_allocations:
        blockers.append('Close the operation allocations first: ' + ', '.join(open_allocations))
    return dict(planned_qty=flt(order.qty), reported_good_qty=good, blockers=blockers)


def _assess(facts, physical_good_qty):
    try:
        return rules.assess(facts, physical_good_qty)
    except ValueError as error:
        _fail(str(error))


def _summary(doc):
    return {k:doc.get(k) for k in ('name','status','work_order','kanban_cycle','original_qty','accepted_qty',
        'unproduced_qty','reason','requested_by','approved_by','replanned_by','closed_by','last_job')}


@frappe.whitelist(methods=['POST'])
def get_context(cycle_name, operator_session_token):
    cycle, order, master, jobs, actor = _auth(cycle_name, operator_session_token)
    doc = _live(order)
    result = dict(cycle=cycle.name, work_order=order.name, company=order.company, permission_mode=actor['mode'],
        short_close=_summary(doc) if doc else None,
        jobs=[dict(name=j.name, operation=j.operation, target=flt(j.for_quantity), good=flt(j.total_completed_qty), docstatus=j.docstatus) for j in jobs])
    try:
        result['facts'] = _facts(cycle, order, master, jobs, after_replan=bool(doc and doc.status == 'Awaiting ERP Settlement'))
    except frappe.ValidationError as error:
        result['facts'] = dict(planned_qty=flt(order.qty), blockers=[str(error)])
    return result


def _authorization(actor):
    names = ('Work Order','Job Card','CFG Kanban Cycle','CFG Kanban Master',DOCTYPE)
    return fingerprint(dict(mode=actor['mode'], employee=actor['profile'].employee,
        browser=actor['session'].terminal_browser_hash, roles=actor['roles'], executor=actor['execution_user'],
        setup=(bridge._authorization(actor) if actor['mode'] == 'Mirrored ERP Roles' else None),
        native_permissions=frappe.permissions.get_user_permissions(actor['session'].terminal_user),
        permissions={name:[{key:p.get(key) for key in ('role','permlevel','if_owner','ignore_user_permissions', *sorted(bridge.model.ACTIONS))}
            for p in frappe.get_meta(name).permissions] for name in names}))


@frappe.whitelist(methods=['POST'])
def submit_action(cycle_name, action, event_token, operator_session_token, physical_good_qty=None, reason=None, short_close=None):
    if action not in rules.ACTIONS:
        bridge._deny('Unsupported production short-close action')
    if not isinstance(event_token, str) or not 16 <= len(event_token) <= 128:
        _fail('A stable short-close request token is required')
    cycle, order, master, jobs, actor = _auth(cycle_name, operator_session_token, interactive=True, lock=True)
    payload = dict(cycle_name=cycle.name, action=action, physical_good_qty=physical_good_qty,
        reason=str(reason or '').strip(), short_close=short_close)
    if action in ('Request Short Close','Withdraw Short Close') and not payload['reason']:
        _fail('Scan or enter a reason before confirming')
    if len(payload['reason']) > 2000:
        _fail('Short-close reason must be at most 2,000 characters')
    key = fingerprint((actor['session'].name, cycle.name, action, event_token))
    old = frappe.db.get_value(bridge.JOB, {'request_key':key}, 'name')
    if old:
        job = frappe.get_doc(bridge.JOB, old)
        if job.request_hash != fingerprint(payload):
            bridge._deny('Retry must keep the exact original short-close inputs')
        _job_actor(job, actor['profile'], actor['session'])
        return bridge._public(job)
    if action == 'Request Short Close':
        if _live(order):
            _fail('This Work Order already has a short-close review; reopen it')
        _assess(_facts(cycle, order, master, jobs), physical_good_qty)
    else:
        doc = _live(order)
        if not doc or doc.name != short_close:
            _fail('Refresh and select the exact active short-close review')
        rules.transition(doc.status, action)
    job = frappe.get_doc(dict(doctype=bridge.JOB, action=action, state='Queued', company=order.company,
        production_cycle=cycle.name, permission_mode=actor['mode'],
        permission_bridge=actor['setup'].name if actor['mode'] == 'Mirrored ERP Roles' else None,
        execution_user=actor['execution_user'], operator_profile=actor['profile'].name,
        employee=actor['profile'].employee, operator_session=actor['session'].name,
        terminal_user=actor['session'].terminal_user, request_key=key, request_hash=fingerprint(payload),
        authorization_hash=_authorization(actor), payload_json=json.dumps(payload), role_snapshot=json.dumps(actor['roles']),
        requested_on=now_datetime(), message='Queued for supervised production review'))
    job.flags.cfg_supervisor_bridge = True
    job.insert(ignore_permissions=True)  # WO row lock serializes duplicates before unique request-key check.
    frappe.enqueue('cfg_kanban.services.supervisor_bridge.execute_job', queue='short',
        enqueue_after_commit=True, job_name='cfg-supervisor-'+job.name, bridge_job=job.name)
    return bridge._public(job)


def _job_actor(job, profile=None, session=None):
    profile = profile or frappe.get_doc('CFG Kanban Operator Profile', job.operator_profile)
    session = session or frappe.get_doc('CFG Kanban Operator Session', job.operator_session)
    if (job.operator_profile != profile.name or job.employee != profile.employee or job.operator_session != session.name
            or job.terminal_user != session.terminal_user):
        bridge._deny('This short-close Job belongs to another operator session')
    cycle, order, master = _owner(job.production_cycle, lock=True)
    actor = _rights(profile, session, cycle, order, master, _jobs(order, lock=True))
    if actor['mode'] != job.permission_mode or actor['execution_user'] != job.execution_user or _authorization(actor) != job.authorization_hash:
        bridge._deny('Short-close permissions changed; refresh and submit a new reviewed request')
    return actor


@contextmanager
def _execution(actor, order):
    marker = MUTATION.set(order.name)
    original = frappe.session.user
    try:
        if actor['mode'] == 'Mirrored ERP Roles':
            with bridge._private(actor):
                yield
        else:
            frappe.set_user(actor['session'].terminal_user)
            yield
    finally:
        MUTATION.reset(marker)
        frappe.set_user(original)


def execute_job(job):
    """Called only by the existing fixed private Supervisor worker."""
    if getattr(frappe.local, 'request', None) is not None:
        bridge._deny('Short close is executed only in the private Supervisor worker')
    if job.state != 'Queued':
        return
    job.db_set(dict(state='Running', started_on=now_datetime()))
    point = 'cfg_short_close_' + secrets.token_hex(8)
    frappe.db.savepoint(point)
    try:
        _enabled()
        actor = _job_actor(job)
        payload = json.loads(job.payload_json)
        if (fingerprint(payload) != job.request_hash or payload['action'] != job.action
                or payload['cycle_name'] != job.production_cycle):
            bridge._deny('Short-close request integrity check failed')
        cycle, order, master = _owner(job.production_cycle, lock=True)
        with _execution(actor, order):
            result = _perform(job, payload, actor, cycle, order, master)
        job.db_set(dict(state='Completed', result_json=json.dumps(result, default=str), finished_on=now_datetime(), message='Production short-close action completed'))
    except Exception as error:
        diagnostic = frappe.get_traceback()
        frappe.db.rollback(save_point=point)
        job.db_set(dict(state='Denied' if isinstance(error, frappe.PermissionError) else 'Failed',
            finished_on=now_datetime(), private_error=diagnostic,
            message=str(error) if isinstance(error, (frappe.ValidationError, ValueError)) else
                'Short close was not completed. Review Company, Supervisor rights and the Job diagnostic.'))


def _save(doc):
    doc.save(ignore_permissions=True)  # Controlled projection; native ERP writes never use this bypass.


def _perform(job, payload, actor, cycle, order, master):
    from cfg_kanban.services.events import record
    jobs = _jobs(order, lock=True)
    action, employee = job.action, actor['profile'].employee
    current = _snapshot(cycle, order, jobs)
    doc = _live(order)
    if action == 'Request Short Close':
        if doc:
            _fail('A short-close review already exists for this Work Order')
        amounts = _assess(_facts(cycle, order, master, jobs), payload['physical_good_qty'])
        doc = frappe.get_doc(dict(doctype=DOCTYPE, status='Requested', company=order.company,
            kanban_master=master.name, kanban_cycle=cycle.name, work_order=order.name, active_work_order=order.name,
            reason=payload['reason'], requested_by=employee, requested_on=now_datetime(),
            snapshot_json=frappe.as_json(current), snapshot_hash=fingerprint(current), **amounts))
        doc.insert(ignore_permissions=True)
    else:
        if not doc or doc.name != payload.get('short_close'):
            _fail('The active short-close review changed; reopen it')
        rules.transition(doc.status, action)
        if action != 'Withdraw Short Close':
            if abs(flt(order.qty)-flt(doc.original_qty)) > EPS:
                _fail('The original Work Order target changed; controlled review is required')
            expected = doc.replanned_snapshot_hash if doc.status == 'Awaiting ERP Settlement' else doc.snapshot_hash
            if fingerprint(current) != expected:
                _fail('Job Card quantity or evidence changed after review; withdraw before replanning, or use controlled recovery after replanning')
        if action == 'Approve Short Close':
            _assess(_facts(cycle, order, master, jobs), doc.accepted_qty)
            doc.update(dict(status='Approved', approved_by=employee, approved_on=now_datetime(), approved_snapshot_hash=fingerprint(current)))
        elif action == 'Replan Short Close':
            _assess(_facts(cycle, order, master, jobs), doc.accepted_qty)
            for jc in jobs:
                if jc.docstatus != 0:
                    continue
                if flt(jc.for_quantity) > flt(jc.total_completed_qty) + EPS:
                    # Same native quantity/material rebuild as ERPNext's Draft form.
                    # Already-full Drafts keep their child IDs and stock references.
                    jc.for_quantity = flt(jc.total_completed_qty)
                    jc.set('items', [])
                    jc.get_required_items()
                    jc.save()  # No loss assignment or native validation bypass.
                    jc.reload()
                if flt(jc.process_loss_qty) > EPS or abs(flt(jc.for_quantity)-flt(jc.total_completed_qty)) > EPS:
                    _fail('Native Job Card replanning did not reconcile to zero process loss')
                jc.submit()
            jobs = _jobs(order, lock=True)
            updated = _snapshot(cycle, order, jobs)
            doc.update(dict(status='Awaiting ERP Settlement', replanned_by=employee, replanned_on=now_datetime(),
                replanned_snapshot_json=frappe.as_json(updated), replanned_snapshot_hash=fingerprint(updated)))
        elif action == 'Finalize Short Close':
            _finalize(doc, cycle, order, master, jobs)
            doc.update(dict(status='Completed', closed_by=employee, closed_on=now_datetime()))
        elif action == 'Withdraw Short Close':
            if not payload['reason']:
                _fail('A withdrawal reason is required')
            doc.update(dict(status='Withdrawn', active_work_order=None, withdrawal_reason=payload['reason']))
    doc.last_job = job.name
    _save(doc)
    record(action, cycle=cycle.name, reference_doctype=DOCTYPE, reference_name=doc.name,
        work_order=order.name, operator=employee, operator_session=job.operator_session,
        terminal_user=job.terminal_user, notes=payload['reason'] or doc.reason,
        payload=dict(original_qty=doc.original_qty, accepted_qty=doc.accepted_qty, unproduced_qty=doc.unproduced_qty,
            job=job.name, permission_mode=job.permission_mode), idempotency_key='short-close:'+job.name)
    return _summary(doc)


def _finalize(doc, cycle, order, master, jobs):
    from cfg_kanban.integrations import erp_feedback
    from erpnext.manufacturing.doctype.work_order.work_order import close_work_order
    facts = _facts(cycle, order, master, jobs, after_replan=True)
    _assess(facts, doc.accepted_qty)
    if any(j.docstatus != 1 or j.status != 'Completed' or flt(j.process_loss_qty) > EPS for j in jobs):
        _fail('All Job Cards must be natively submitted, Completed and free of process loss')
    received = erp_feedback._submitted_finished_goods_qty(cycle.name, order.name, order.production_item)
    if abs(received-flt(doc.accepted_qty)) > EPS or abs(flt(order.produced_qty)-received) > EPS:
        _fail('Submit the exact accepted good quantity through Manufacture before finalizing short close')
    _assert_material_balance(order, cycle, jobs)
    _assert_output_settlement(order)
    # Existing reconciler independently checks Drafts, draws, hoppers, QC and related Cards.
    marker = CLOSING.set(doc)
    try:
        close_work_order(order.name, 'Closed')  # Native permission, planned-quantity and status handling.
        result = erp_feedback.reconcile_physical_production_cycle(cycle.name,
            reference_doctype=DOCTYPE, reference_name=doc.name)
        if not result.get('completed'):
            _fail(result.get('reason') or 'Production settlement is incomplete')
        cycle.reload()
        cycle.db_set(dict(production_short_close=doc.name, production_short_close_basis='Approved Unproduced Short Close', unproduced_qty=doc.unproduced_qty))
        entries = frappe.get_all('Stock Entry', filters={'work_order':order.name,'docstatus':1}, fields=['name','purpose','fg_completed_qty'], order_by='name')
        doc.settlement_entries_json = frappe.as_json(entries)
    finally:
        CLOSING.reset(marker)


def _assert_material_balance(order, cycle, jobs):
    warehouses = sorted({w for w in [order.wip_warehouse, *[j.wip_warehouse for j in jobs]] if w})
    if not warehouses or order.skip_transfer:
        return
    balances = frappe.db.sql("""select sle.item_code, sle.warehouse, ifnull(sle.batch_no,'') as batch_no,
        sum(sle.actual_qty) as balance from `tabStock Ledger Entry` sle
        inner join `tabStock Entry` se on sle.voucher_type='Stock Entry' and se.name=sle.voucher_no
        inner join `tabStock Entry Detail` sed on sed.name=sle.voucher_detail_no
        where se.docstatus=1 and ifnull(sle.is_cancelled,0)=0
        and (se.work_order=%(order)s or se.cfg_kanban_cycle=%(cycle)s)
        and sle.warehouse in %(warehouses)s and ifnull(sed.is_finished_item,0)=0
        group by sle.item_code,sle.warehouse,ifnull(sle.batch_no,'')""",
        dict(warehouses=tuple(warehouses),order=order.name,cycle=cycle.name), as_dict=True)
    remaining = [r.item_code for r in balances if abs(flt(r.balance)) > EPS]
    if remaining:
        _fail('Reconcile / return the remaining authoritative WIP material before short close: '+', '.join(remaining))


def _assert_output_settlement(order):
    # A native Manufacture receipt must have adopted every original declaration,
    # container fill and pending top-up; an equivalent Item/Batch is not a substitute.
    rows = frappe.get_all('CFG Kanban Output Declaration', filters={'work_order':order.name,
        'status':['not in',['Posted','Cancelled','Voided']]}, pluck='name')
    if rows:
        _fail('Post or reconcile the exact output declarations before final close: '+', '.join(rows))


def closure_qty(cycle, order):
    """Not a public exception flag: only the approved finalizer can lower the closure threshold."""
    doc = CLOSING.get()
    if (not doc or MUTATION.get() != order.name or doc.status != 'Awaiting ERP Settlement'
            or doc.kanban_cycle != cycle.name or doc.work_order != order.name
            or flt(doc.original_qty) != flt(cycle.effective_cycle_qty or cycle.planned_qty)):
        return None
    return flt(doc.accepted_qty)


def assert_execution_open(cycle_name):
    """Serialize floor mutations against requests; never freeze a reused Card's next WO."""
    if not cycle_name:
        return
    name = frappe.db.get_value('CFG Kanban Cycle', cycle_name, 'work_order')
    if not name:
        return
    order = frappe.get_doc('Work Order', name, for_update=True)
    if order.status == 'Closed':
        _fail('This Work Order is Closed; further production execution is not allowed')
    if MUTATION.get() == name:
        return
    doc = _live(order)
    if doc:
        _fail('Production is frozen by Short Close '+doc.name+'; use its approved settlement/recovery workflow')


def validate_native(doc, method=None):
    """Protect direct native writes as well as scanned actions during an active disposition."""
    name = doc.name if doc.doctype == 'Work Order' else doc.get('work_order')
    if not name or doc.is_new() and doc.doctype == 'Work Order':
        return
    order = frappe.get_doc('Work Order', name, for_update=True)
    disposition = _live(order)
    if not disposition:
        return
    if disposition.status == 'Completed' and doc.doctype == 'Work Order' and CLOSING.get() is None:
        _fail('Finalized short-close Work Order is locked; use controlled recovery')
    if doc.doctype == 'Work Order':
        if abs(flt(doc.qty)-flt(disposition.original_qty)) > EPS:
            _fail('Short close preserves the original Work Order target')
        if method == 'before_cancel':
            _fail('This Work Order has a short-close disposition; use controlled recovery')
        return
    if doc.doctype == 'Job Card':
        if MUTATION.get() != name:
            _fail('Job Cards are frozen by Short Close '+disposition.name)
    elif doc.doctype == 'Stock Entry':
        if disposition.status == 'Completed' or method == 'before_cancel':
            _fail('Finalized short-close settlement is locked; use controlled recovery')
        if disposition.status != 'Awaiting ERP Settlement':
            _fail('Approve and replan the short close before ERP settlement')
        if doc.purpose not in ('Manufacture','Material Consumption for Manufacture','Material Transfer for Manufacture'):
            _fail('This Stock Entry is outside short-close production settlement')
        if doc.purpose == 'Manufacture':
            if flt(doc.get('process_loss_qty')) > EPS or flt(doc.fg_completed_qty) > flt(disposition.accepted_qty)-flt(order.produced_qty)+EPS:
                _fail('Manufacture cannot exceed the accepted short-close quantity or invent process loss')
        if doc.purpose == 'Material Transfer for Manufacture' and not cint(doc.get('is_return')):
            _fail('No new raw-material transfers after short-close approval; only controlled returns are allowed')


@frappe.whitelist(methods=['POST'])
def list_reviews(operator_session_token, limit=100):
    """Approved queue projection, never a generic DocType permission override."""
    from cfg_kanban.services.operator_auth import _require_terminal_user
    _require_terminal_user()
    if not cint(frappe.get_single('CFG Kanban Settings').get('enable_production_short_close')):
        return dict(enabled=False, rows=[])
    profile, session = bridge._operator(operator_session_token)
    rows = frappe.get_all(DOCTYPE, filters={'status':['in',list(rules.ACTIVE)]},
        fields=['name','kanban_cycle'], order_by='creation asc', limit_page_length=min(max(cint(limit),1),200))
    result = []
    for row in rows:
        cycle, order, master = _owner(row.kanban_cycle)
        try:
            _rights(profile, session, cycle, order, master, _jobs(order))
        except frappe.PermissionError:
            continue
        result.append(_summary(frappe.get_doc(DOCTYPE, row.name)))
    return dict(enabled=True, employee=profile.employee, session=session.name, started_on=session.started_on, rows=result)
