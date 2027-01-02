"""Verified reject/loss balances for existing production completion actions.

No stock, target, progress or permission writes. Native v15 calculates Job Card
loss from its remaining target; immutable Kanban reject facts must substantiate
that loss before it counts as completed work here.
"""
import math

import frappe
from frappe.utils import cint, flt

from cfg_kanban.services.permission_bridge_model import fingerprint

EPS = 0.000001
PROGRESS = 'CFG Kanban Operation Progress'


def _number(value):
    result = flt(value)
    if not math.isfinite(result):
        frappe.throw('Production completion quantities must be finite.')
    return result


def job_balance(job):
    """Read-only preview; missing work is never inferred to be rejected work."""
    target, good, loss = (_number(job.get(key)) for key in
                         ('for_quantity', 'total_completed_qty', 'process_loss_qty'))
    value = dict(target_qty=target, good_qty=good, loss_qty=loss, processed_qty=good+loss,
                 ready=False, reason=None, progress=[])
    if min(target, good, loss) < 0:
        value['reason'] = 'Negative production quantities need controlled correction.'
        return value
    if loss <= EPS:
        value['ready'] = good + EPS >= target
        if not value['ready']:
            value['reason'] = f'Job Card {job.name} has {good} good of {target}; its remaining work is not a verified reject.'
        return value
    if target <= EPS or good <= EPS or abs(good+loss-target) > EPS:
        value['reason'] = 'Good output plus native process loss must equal the unchanged Job Card target.'
        return value
    if job.get('doctype') != 'Job Card':
        job = frappe.get_doc('Job Card', job.name)
    rows = frappe.get_all(PROGRESS, filters={'linked_job_card': job.name, 'cancelled': 0,
        'source': ['in', ['Operator', 'Correction']]}, fields=['name', 'process_execution', 'source',
        'good_qty', 'reject_qty', 'processed_qty', 'correction_request', 'adjustment_proposal'],
        order_by='name asc', limit_page_length=0)
    execution_ids = sorted({row.process_execution for row in rows if row.process_execution})
    owners = {row.name:row.job_card for row in frappe.get_all('CFG Kanban Process Execution',
        filters={'name':['in',execution_ids]}, fields=['name','job_card'],limit_page_length=0)} if execution_ids else {}
    actual_good = actual_reject = actual_processed = 0
    progress = []
    for row in rows:
        execution = owners.get(row.process_execution)
        if execution != job.name or (row.source == 'Correction' and not (row.correction_request or row.adjustment_proposal)):
            value['reason'] = 'Progress ownership/correction evidence requires controlled review.'
            return value
        actual_good += _number(row.good_qty)
        actual_reject += _number(row.reject_qty)
        actual_processed += _number(row.processed_qty)
        progress.append(row.name)
    if (abs(actual_good-good) > EPS or abs(actual_reject-loss) > EPS or
            abs(actual_processed-good-loss) > EPS):
        value['reason'] = (f'Job Card {job.name}: native good/loss is {good}/{loss}, but recorded '
                           f'Kanban good/reject/processed is {actual_good}/{actual_reject}/{actual_processed}. '
                           'Review or correct the original progress; do not invent another good piece or repeat recorded work.')
        return value
    value['ready'] = True
    value['progress'] = progress
    return value


def assert_job_balance(job):
    balance = job_balance(job)
    if not balance['ready']:
        frappe.throw(balance['reason'])
    return balance


def order_balance(order):
    """Native operation-row loss is a ceiling, never a sum across mirrored cards.

    The small loss adapter requires unambiguous native Job Card/operation rows
    and exact recorded rejects. More complex inherited/multi-stage loss cannot
    silently borrow this disposition.
    """
    operations = list(order.get('operations') or [])
    native_loss = max([_number(row.get('process_loss_qty')) for row in operations] or [0])
    value = dict(enabled=False, target_qty=_number(order.qty), good_qty=_number(order.qty), loss_qty=0,
                 jobs=[], progress=[])
    if native_loss <= EPS and _number(order.get('process_loss_qty')) <= EPS:
        return value
    if not operations or native_loss <= EPS:
        frappe.throw('Recorded Work Order loss needs matching native operation evidence.')
    jobs = [frappe.get_doc('Job Card', row.name) for row in frappe.get_all('Job Card',
        filters={'work_order': order.name, 'docstatus': ['<', 2]}, fields=['name'], limit_page_length=0)]
    if not jobs or any(cint(j.docstatus) != 1 or j.status != 'Completed' for j in jobs):
        frappe.throw('Complete and submit all Job Cards before settling rejected production.')
    evidence, total_reject = [], 0
    operation_names = {row.name for row in operations}
    for job in jobs:
        if job.work_order != order.name or job.company != order.company or job.operation_id not in operation_names or job.get('is_corrective_job_card'):
            frappe.throw('Reject completion needs exact Work Order operation-row ownership; reconcile the Job Cards first.')
        balance = assert_job_balance(job)
        total_reject += balance['loss_qty']
        evidence += balance['progress']
    if abs(total_reject-native_loss) > EPS:
        frappe.throw('Multi-operation loss does not have one matching reject balance. Use controlled loss review; losses are not added or copied across operations.')
    for operation in operations:
        own = [j for j in jobs if j.operation_id == operation.name]
        good, loss = sum(_number(j.total_completed_qty) for j in own), sum(_number(j.process_loss_qty) for j in own)
        if (not own or abs(good-_number(operation.completed_qty)) > EPS or abs(loss-_number(operation.process_loss_qty)) > EPS or
                abs(good+loss-_number(order.qty)) > EPS):
            frappe.throw('Native Job Card and Work Order operation quantities differ; reconcile before reject settlement.')
    final = sorted(operations, key=lambda row: row.idx)[-1]
    good = sum(_number(j.total_completed_qty) for j in jobs if j.operation_id == final.name)
    if abs(good+native_loss-_number(order.qty)) > EPS:
        frappe.throw('Final accepted output and recorded loss do not balance the original Work Order target.')
    value.update(enabled=True, good_qty=good, loss_qty=native_loss, jobs=sorted(j.name for j in jobs), progress=sorted(set(evidence)))
    value['evidence_hash'] = fingerprint(value)
    return value


def submitted_balance(order, exclude=None):
    """Read native Manufacture headers AND actual finished stock rows once each."""
    value = dict(good_qty=0, loss_qty=0, gross_qty=0, entries=[])
    for row in frappe.get_all('Stock Entry', filters={'work_order': order.name, 'purpose': 'Manufacture',
                              'docstatus': 1}, fields=['name'], limit_page_length=0):
        if row.name == exclude:
            continue
        entry = frappe.get_doc('Stock Entry', row.name)
        if entry.company != order.company:
            frappe.throw('Submitted Manufacture Company differs from its Work Order.')
        gross, loss = _number(entry.fg_completed_qty), _number(entry.get('process_loss_qty'))
        outputs = [r for r in entry.items if r.item_code == order.production_item and r.t_warehouse and not r.s_warehouse]
        good = sum(_number(r.get('transfer_qty') or (_number(r.qty)*_number(r.get('conversion_factor') or 1))) for r in outputs)
        if not outputs or min(gross, loss, good) < 0 or abs(good+loss-gross) > EPS:
            frappe.throw('Submitted Manufacture header, loss and finished-stock rows differ; reconcile ERP evidence first.')
        value['good_qty'] += good; value['loss_qty'] += loss; value['gross_qty'] += gross
        value['entries'].append(entry.name)
    if (abs(value['good_qty']-_number(order.produced_qty)) > EPS or
            abs(value['loss_qty']-_number(order.get('process_loss_qty'))) > EPS):
        frappe.throw('Work Order good/loss totals differ from submitted Manufacture; reconcile ERP feedback first.')
    return value


def receipt_quantities(order, accepted_qty, exclude=None):
    accepted = _number(accepted_qty)
    balance = order_balance(order)
    if not balance['enabled']:
        return dict(good_qty=accepted, gross_qty=accepted, loss_qty=0, evidence_hash=None)
    posted = submitted_balance(order, exclude)
    if accepted <= EPS or abs(accepted-(balance['good_qty']-posted['good_qty'])) > EPS:
        frappe.throw('Receive the exact final remaining accepted quantity for reject-aware completion: ' + str(max(0,balance['good_qty']-posted['good_qty'])))
    if posted['loss_qty'] > EPS:
        frappe.throw('This Work Order loss is already posted. Do not post it again; use controlled review for further receipts.')
    gross = accepted + balance['loss_qty']
    if abs(posted['gross_qty']+gross-balance['target_qty']) > EPS:
        frappe.throw('Manufacture gross quantity would not balance the unchanged Work Order target.')
    return dict(good_qty=accepted, gross_qty=gross, loss_qty=balance['loss_qty'], evidence_hash=balance['evidence_hash'])


def validate_receipt(entry):
    if not entry.get('cfg_kanban_cycle') or entry.get('purpose') != 'Manufacture' or not entry.get('work_order'):
        return
    order = frappe.get_doc('Work Order', entry.work_order)
    balance = order_balance(order)
    if not balance['enabled']:
        if _number(entry.get('process_loss_qty')) > EPS:
            frappe.throw('Kanban Manufacture loss requires matching recorded reject and submitted Job Card evidence.')
        return
    if entry.company != order.company or frappe.db.get_value('CFG Kanban Cycle', entry.cfg_kanban_cycle, 'work_order') != order.name:
        frappe.throw('Reject settlement must use the exact owning Work Order and Company.')
    outputs = [r for r in entry.items if r.item_code == order.production_item and r.t_warehouse and not r.s_warehouse]
    accepted = sum(_number(r.get('transfer_qty') or (_number(r.qty)*_number(r.get('conversion_factor') or 1))) for r in outputs)
    expected = receipt_quantities(order, accepted, entry.name)
    if (len(outputs) != 1 or abs(_number(entry.fg_completed_qty)-expected['gross_qty']) > EPS or
            abs(_number(entry.get('process_loss_qty'))-expected['loss_qty']) > EPS):
        frappe.throw('Manufacture must retain its verified gross quantity, process loss and accepted finished-stock quantity.')
    if entry.name:
        from cfg_kanban.services.events import record
        from cfg_kanban.services.idempotency import canonical_key
        record('Reject-aware Manufacture Balance Verified', cycle=entry.cfg_kanban_cycle, work_order=order.name,
            reference_doctype='Stock Entry', reference_name=entry.name, qty=accepted,
            payload={'quantities':expected,'jobs':balance['jobs'],'progress':balance['progress']},
            idempotency_key=canonical_key('reject-aware-manufacture',entry.name,expected))


def closure_good_qty(cycle, order, received_qty):
    balance = order_balance(order)
    if not balance['enabled']:
        return None
    if (order.get('sales_order') or order.get('production_plan') or cycle.get('production_policy') in
            ('Sales Order Exact Quantity', 'Customer Make-to-Order')):
        frappe.throw('Demand-linked production needs its existing authorized demand disposition before reject-adjusted Card release.')
    if abs(_number(cycle.effective_cycle_qty or cycle.planned_qty)-balance['target_qty']) > EPS:
        frappe.throw('Cycle and original Work Order target differ; reconcile before release.')
    posted = submitted_balance(order)
    if (abs(posted['gross_qty']-balance['target_qty']) > EPS or abs(posted['good_qty']-balance['good_qty']) > EPS or
            abs(posted['loss_qty']-balance['loss_qty']) > EPS or abs(_number(received_qty)-posted['good_qty']) > EPS):
        frappe.throw('Reject-aware Card release requires the exact submitted good output and loss balance.')
    return balance['good_qty']
