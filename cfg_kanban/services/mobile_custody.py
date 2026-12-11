"""Paired My Tasks adapter over the same exact-item/exact-loan custody service.

No new ERP role or native document access. The validated device supplies Employee,
Company and a device-bound business request identity. QR input is resolved before
queue storage; cached results are rebuilt under current scope on every receipt.
"""
import frappe
from cfg_kanban.services import custody, custody_access as access, mobile_access
from cfg_kanban.services.permission_bridge_model import fingerprint

FIELDS = {
    'custody_list': {'company', 'mode', 'home_point'},
    'custody_context': {'company', 'item_name', 'scan_value'},
    'custody_history': {'company', 'item_name'},
    'custody_people': {'company', 'item_name', 'purpose'},
    'custody_perform': {'company', 'item_name', 'action', 'expected_revision', 'expected_loan', 'values'},
    'custody_receipt': {'company', 'item_name', 'mobile_request_id'},
    'custody_requests': {'company'},
}


def available(actor, company):
    from cfg_kanban.services.mobile_operations import panels
    return bool(custody.enabled() and 'My Tasks' in panels(actor, company))


def request_key(actor, request_id):
    if not isinstance(request_id, str) or not 16 <= len(request_id) <= 128:
        access.deny('Use the original mobile request identity for custody readback')
    return fingerprint(dict(device=actor['device'].name, request=request_id))


def authorize(actor, operation, args, *, from_storage=False):
    from cfg_kanban.services import mobile_operations as mobile
    allowed = FIELDS.get(operation, set())
    if from_storage and operation == 'custody_perform':
        allowed = allowed | {'verified_item_scan'}
    if operation not in FIELDS or set(args) - allowed:
        access.deny('Unsupported mobile custody operation or inputs')
    company = args.get('company')
    if not isinstance(company, str) or not company:
        access.deny('Select the exact paired Company for Take & Return')
    mobile._company(actor, company)
    if not available(actor, company):
        access.deny('Enable Take & Return and paired My Tasks access for this Company')
    if operation in ('custody_perform', 'custody_people') and not mobile_access.can_operate(actor['profile'], company, 'My Tasks'):
        access.deny('This profile permits mobile viewing only for My Tasks in this Company')
    with access.company_permissions(actor['session'].terminal_user):
        if not access.company_allowed(actor['profile'], company):
            access.deny()
        if operation in ('custody_list', 'custody_requests'):
            return company
        item = custody._lookup(args.get('item_name'), args.get('scan_value'))
        if item.company != company:
            access.deny('This item belongs to a different Company; choose its paired Company first')
        loan = custody._active(item)
        access.scope(item, actor['profile'], loan)
        if operation == 'custody_context':
            # Store the scoped native reference, never the opaque QR in the Job.
            args['item_name'] = item.name
            args.pop('scan_value', None)
        if operation == 'custody_perform':
            try:
                values = frappe.parse_json(args.get('values')) if isinstance(args.get('values'), str) else args.get('values') or {}
                args['values'] = custody.model.values(args.get('action'), values)
                args['expected_revision'] = custody.model.integer(args.get('expected_revision'))
            except (ValueError, TypeError, OverflowError) as error:
                frappe.throw(str(error))
            if args.get('expected_loan') is not None and not isinstance(args['expected_loan'], str):
                access.deny('Use one exact expected custody loan')
            if args.get('action') in ('accept_handover', 'accept_assignment'):
                # Only public submission can supply the physical QR. Resolve it
                # before encrypted queue storage; clients cannot supply this
                # server-only marker. Keep the saved revision for exact retry
                # readback after a successful acceptance changed current state.
                if from_storage:
                    if type(args.get('verified_item_scan')) is not int or args['verified_item_scan'] != args['expected_revision']:
                        access.deny('This mobile acceptance has no verified item scan')
                else:
                    custody.handover.verify_scan(item, args['values'].get('item_scan'))
                    args['values'].pop('item_scan', None)
                    args['verified_item_scan'] = args['expected_revision']
            elif 'verified_item_scan' in args:
                access.deny('Verified scans are only for recipient acceptance')
            if args['values'].get('location_scan'):
                # A saved Location Card reference is sufficient for the native
                # service and avoids retaining its scanned QR in queue/audit data.
                old = frappe.get_doc(custody.LOAN, args.get('expected_loan')) if args.get('expected_loan') else loan
                if not old or old.item != item.name or not old.require_home_scan or not access.details(item, actor['profile'], old):
                    access.deny('Home scanning must belong to this exact permitted self-service loan')
                if from_storage:
                    # Historical readback is not another physical return. A
                    # disabled/replaced Location must not hide a saved receipt.
                    # A fresh worker write still validates it in core.perform.
                    if args['values']['location_scan'] != old.home_location_card:
                        access.deny('Stored return identity does not match its saved home Location Card')
                else:
                    location = custody._home_location(item, old, args['values']['location_scan'])
                    args['values']['location_scan'] = location.name
        if operation == 'custody_people':
            custody._people(actor['profile'], item.name, args.get('purpose'))
        if operation == 'custody_receipt':
            request_key(actor, args.get('mobile_request_id'))
    return company


def _channel(actor, company, value):
    """View-only paired access cannot retain actionable controls in a result."""
    if isinstance(value, dict) and 'actions' in value:
        value = dict(value)
        if not mobile_access.can_operate(actor['profile'], company, 'My Tasks'):
            value.update(actions={key: False for key in value['actions']}, can_issue=False, can_receive=False)
    return value


def current_result(actor, operation, args, nonce=None):
    authorize(actor, operation, args, from_storage=True)
    profile = actor['profile']
    with access.company_permissions(actor['session'].terminal_user):
        if operation == 'custody_requests':
            from cfg_kanban.services.mobile_identity import JOB
            from frappe.utils.password import decrypt
            result = []
            for job in frappe.get_all(JOB, filters={'device': actor['device'].name, 'employee': profile.employee,
                    'company': args['company'], 'operation': 'custody_perform'},
                    fields=['name', 'state', 'requested_on', 'encrypted_request'], order_by='creation desc,name desc', limit_page_length=20):
                saved = frappe.parse_json(decrypt(job.encrypted_request))
                item = custody._item(saved.get('item_name'))
                if item.company != args['company'] or not access.scope(item, profile, custody._active(item), strict=False):
                    continue
                result.append(dict(name=job.name, state=job.state, requested_on=job.requested_on,
                                   item=item.name, item_reference=item.item_reference,
                                   action=custody.model.ACTIONS.get(saved.get('action'), ('Custody',))[0]))
            return result
        if operation == 'custody_list':
            result = custody._list_items(profile, args.get('mode') or 'My Open Loans', args['company'], args.get('home_point'))
            return dict(result, rows=[_channel(actor, args['company'], row) for row in result['rows']])
        if operation == 'custody_context':
            return _channel(actor, args['company'], custody._context(profile, item_name=args['item_name']))
        if operation == 'custody_history':
            return custody._history(profile, args['item_name'])
        if operation == 'custody_people':
            return custody._people(profile, args['item_name'], args.get('purpose'))
        key = request_key(actor, args['mobile_request_id']) if operation == 'custody_receipt' else nonce
        if not key:
            access.deny('Use the original device-bound custody request')
        result = custody._receipt(profile, args['item_name'], key)
        if operation == 'custody_perform' and result['state'] != 'Recorded':
            access.deny('No committed custody result was found; review the current item before a new confirmation')
        return dict(result, current=_channel(actor, args['company'], result['current']))


def invoke(actor, operation, args, nonce):
    authorize(actor, operation, args, from_storage=True)
    if operation == 'custody_perform':
        import contextlib
        scan = custody.handover.mobile_scan(args['item_name'], args['verified_item_scan'],
            args['values']['handover_request'] if args.get('action') == 'accept_handover' else args['expected_loan']) if args.get('action') in ('accept_handover', 'accept_assignment') else contextlib.nullcontext()
        with scan:
            result = custody.perform(item_name=args['item_name'], action=args.get('action'),
                expected_revision=args.get('expected_revision'), expected_loan=args.get('expected_loan'),
                request_token=nonce, operator_session_token=None, values=args.get('values'))
        return dict(result, current=_channel(actor, args['company'], result['current']))
    return current_result(actor, operation, args, nonce)
