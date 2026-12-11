"""Employee issues extend the same custody Loan; acceptance is never inferred.

Pending issue reserves the Item for its named recipient. Rejected/expired issues
keep that fence until a receiver confirms physical recovery. No inventory posting.
"""
import frappe
from frappe.utils import add_to_date, cint, get_datetime, now_datetime
from cfg_kanban.services import custody as core, custody_access as access, custody_model as model


def date(value, label, *, required=False, future=False):
    if not value:
        if required:
            frappe.throw('Choose ' + label)
        return None
    try:
        parsed = get_datetime(value)
    except (ValueError, TypeError, OverflowError):
        frappe.throw('Enter a valid ' + label)
    if getattr(parsed, 'tzinfo', None) is not None:
        frappe.throw('Enter ' + label + ' in the site timezone, without a timezone suffix')
    if future and parsed <= now_datetime():
        frappe.throw(label + ' must be later than now')
    return parsed


def defaults(item):
    return dict(review_on=add_to_date(now_datetime(), days=cint(item.get('assignment_review_days') or 90)),
                acceptance_minutes=cint(item.get('assignment_acceptance_minutes') or 1440))


def preload(loans):
    """Batch the minimal personnel facts for a custodian's assignment list."""
    cache = access.READS.get()
    names = {loan.get(field) for loan in loans if loan.card_type == model.ASSIGNMENT
             for field in ('holder', 'borrower', 'issued_by', 'assignment_accepted_by', 'assignment_last_review_by') if loan.get(field)}
    if cache is None or not names:
        return
    employees = {row.name: row for row in frappe.get_all('Employee', filters={'name':['in',sorted(names)]},
        fields=['name','employee_name','company','status'], limit_page_length=0)}
    profiles = {row.employee: row.name for row in frappe.get_all('CFG Kanban Operator Profile',
        filters={'employee':['in',sorted(names)],'active':1}, fields=['name','employee'], limit_page_length=0)}
    for name in names:
        employee = employees.get(name)
        cache[('employee',name)] = employee
        cache[('name',name)] = (employee.employee_name or name) if employee else name
        cache[('assignment_holder_profile',name)] = profiles.get(name)


def projection(item, loan, profile, detailed):
    if item.card_type != model.ASSIGNMENT:
        return None
    now = now_datetime()
    result = dict(review_due=model.review_due(loan, now, get_datetime),
                  return_overdue=model.return_overdue(loan, now, get_datetime),
                  acceptance_expired=model.assignment_expired(loan, now, get_datetime))
    if not loan:
        return dict(result, defaults=defaults(item))
    if not detailed:
        return result
    fields = ('assignment_acceptance_due_on', 'assignment_decision', 'assignment_decided_by', 'assignment_decided_on',
        'assignment_decision_reason', 'assignment_accepted_by', 'assignment_accepted_on', 'assignment_issue_condition',
        'assignment_review_on', 'assignment_initial_review_on', 'assignment_planned_return_on', 'assignment_initial_return_on',
        'assignment_last_review_by', 'assignment_last_review_on', 'assignment_last_review_note',
        'assignment_return_requested_by', 'assignment_return_requested_on', 'assignment_return_request_reason', 'assignment_return_condition')
    result.update({field: loan.get(field) for field in fields})
    policy = frappe.parse_json(loan.policy_json) or {}
    result['next_review_default_on'] = add_to_date(now, days=cint(policy.get('assignment_review_days') or 90))
    result.update(recipient=loan.borrower, recipient_name=core._name(loan.borrower),
                  accepted_by_name=core._name(loan.get('assignment_accepted_by')),
                  reviewed_by_name=core._name(loan.get('assignment_last_review_by')))
    employee = access._read(('employee', loan.holder), lambda: frappe.db.get_value('Employee', loan.holder, ['company','status'], as_dict=True))
    profile_name = access._read(('assignment_holder_profile', loan.holder), lambda: frappe.db.get_value(
        'CFG Kanban Operator Profile', {'employee': loan.holder, 'active': 1}, 'name'))
    result['holder_profile_active'] = bool(employee and employee.status == 'Active' and profile_name)
    return result


def decision(loan, status, profile=None, reason=None):
    loan.assignment_decision = status
    loan.assignment_decided_by = profile.employee if profile else None
    loan.assignment_decided_on = now_datetime()
    loan.assignment_decision_reason = reason or None
    loan.status = model.ASSIGNMENT_RECOVERY
    core._save(loan)


def transition(item, loan, action, values, profile):
    now = now_datetime()
    if action == 'issue_assignment':
        recipient = access.named_profile(values['recipient'], item.company, item.borrower_responsibility)
        if not access.borrower(item, recipient) or not cint(recipient.get('can_start')):
            access.deny('Choose an eligible active Employee with Start authority to accept the assignment')
        review = date(values.get('review_on'), 'Review Due', required=True, future=True)
        planned = date(values.get('planned_return_on'), 'Planned Return By', future=True)
        minutes = model.integer(item.get('assignment_acceptance_minutes') or 1440, 1, 10080)
        loan = core._save(frappe.get_doc(dict(doctype=core.LOAN, item=item.name, company=item.company, card_type=model.ASSIGNMENT,
            item_reference_snapshot=item.item_reference, item_name_snapshot=item.display_name, policy_json=frappe.as_json(core._policy(item)),
            borrower=recipient.employee, holder=profile.employee, issued_by=profile.employee, issued_on=now,
            status=model.ASSIGNMENT_PENDING, open_item_key=item.name, return_policy='Custodian Confirmation',
            home_point=item.home_point, allow_return_report=0, require_home_scan=0,
            custodian_employee=item.custodian_employee, custodian_responsibility=item.custodian_responsibility,
            handover_enabled=bool(item.get('allow_shift_handover')), handover_expiry_minutes=item.get('handover_expiry_minutes') or 30,
            assignment_acceptance_due_on=add_to_date(now, minutes=minutes), assignment_decision='Pending',
            assignment_issue_condition=values['condition_note'], assignment_review_on=review, assignment_initial_review_on=review,
            assignment_planned_return_on=planned, assignment_initial_return_on=planned)))
        item.current_loan = loan.name
        return loan
    if not loan or loan.card_type != model.ASSIGNMENT:
        access.deny('Choose the exact open Employee Assignment')
    if action == 'accept_assignment':
        if profile.employee != loan.borrower or loan.status != model.ASSIGNMENT_PENDING:
            access.deny('Only the named recipient may accept this exact assignment')
        if model.assignment_expired(loan, now, get_datetime):
            frappe.throw('This issue expired. The issuer remains accountable until physical recovery is confirmed')
        if not values.get('physical_verified'):
            frappe.throw('Confirm you physically received and checked the assigned item')
        if values.get('item_scan'):
            core.handover.verify_scan(item, values['item_scan'])
        elif core.handover.MOBILE_SCAN.get() != (item.name, cint(item.state_revision), loan.name):
            frappe.throw("Scan this item's current permanent QR before accepting its assignment")
        loan.status, loan.holder = 'Assigned', profile.employee
        loan.assignment_decision, loan.assignment_decided_by, loan.assignment_decided_on = 'Accepted', profile.employee, now
        loan.assignment_accepted_by, loan.assignment_accepted_on = profile.employee, now
        core._save(loan)
    elif action in ('reject_assignment', 'cancel_assignment', 'expire_assignment'):
        if action == 'expire_assignment' and not model.assignment_expired(loan, now, get_datetime):
            frappe.throw('The assignment acceptance deadline has not expired')
        decision(loan, {'reject_assignment':'Rejected','cancel_assignment':'Cancelled','expire_assignment':'Expired'}[action],
                 profile, values.get('reason') or 'Acceptance window expired')
    elif action == 'clear_assignment':
        if not values.get('physical_verified') or values.get('unaccepted_disposition') not in ('Never Handed Out','Physically Received Back'):
            frappe.throw('Confirm physical recovery and whether the item was never handed out or physically received back')
        if loan.status == model.ASSIGNMENT_PENDING:
            expired = model.assignment_expired(loan, now, get_datetime)
            decision(loan, 'Expired' if expired else 'Cancelled', profile, values['reason'])
        loan.assignment_return_condition = values['condition_note']
        core._closed(loan, profile)
        item.current_loan = None
    elif action in ('review_assignment','change_assignment_dates'):
        loan.assignment_review_on = date(values.get('review_on'), 'Review Due', required=True, future=action=='review_assignment')
        if action == 'review_assignment':
            loan.assignment_last_review_by, loan.assignment_last_review_on = profile.employee, now
            loan.assignment_last_review_note = values['reason']
        else:
            loan.assignment_planned_return_on = date(values.get('planned_return_on'), 'Planned Return By')
        core._save(loan)
    elif action == 'request_assignment_return':
        loan.status = 'Return Requested'
        loan.assignment_return_requested_by, loan.assignment_return_requested_on = profile.employee, now
        loan.assignment_return_request_reason = values['reason']
        core._save(loan)
    elif action == 'receive_assignment':
        if not values.get('physical_verified'):
            frappe.throw('Confirm physical receipt before closing this assignment')
        loan.assignment_return_condition = values['condition_note']
        # Offboarding may already have disabled the holder's profile. Naming
        # that exact recorded holder as hand-in actor grants them no access.
        handed_in = loan.holder if values.get('handed_in_by') == loan.holder else core._hand_in(values, item)
        core._closed(loan, profile, handed_in)
        item.current_loan = None
    return loan


def expire_due():
    if getattr(frappe.local, 'request', None) is not None:
        access.deny('Assignment expiry runs only in the background worker')
    if not core.enabled():
        return
    rows = frappe.get_all(core.LOAN, filters={'card_type':model.ASSIGNMENT,'status':model.ASSIGNMENT_PENDING,
        'assignment_acceptance_due_on':['<=',now_datetime()]}, fields=['item'], order_by='item asc', limit_page_length=100)
    for row in rows:
        try:
            with access.batched_scope():
                item = core._lock(core.ITEM, row.item)
                loan = core._active(item, lock=True)
                if model.assignment_expired(loan, now_datetime(), get_datetime):
                    previous, holder = loan.status, loan.holder
                    decision(loan, 'Expired', reason='Acceptance window expired; physical recovery is still required')
                    item.state_revision = cint(item.state_revision) + 1
                    item.availability = model.availability(item, loan)
                    core._save(item)
                    core._event(item, loan, model.ACTIONS['expire_assignment'][0], previous_state=previous,
                        previous_holder=holder, reason=loan.assignment_decision_reason,
                        details=dict(assignment_recipient=loan.borrower, assignment_decision='Expired'),
                        request_key=core.canonical_key('custody-assignment-expiry',loan.name), system_generated=True)
            frappe.db.commit()
        except Exception:
            frappe.db.rollback()
            frappe.log_error(title='Custody assignment expiry failed')
