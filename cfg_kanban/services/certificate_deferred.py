"""Durable physical finish and exact-source ERP continuation. No browser tokens.

The existing Run is the settlement record. Native Repack, source binding,
certificate issuance and quantity ledgers remain authoritative.
"""
import contextlib
from contextvars import ContextVar

import frappe
from frappe.utils import cint, getdate, now_datetime

from cfg_kanban.services import certificate_inputs as material
from cfg_kanban.services import permission_bridge_model as permissions
from cfg_kanban.services.events import record
from cfg_kanban.services.idempotency import canonical_key
from cfg_kanban.services.state_machine import set_cycle_state, transition_card

ACTOR = ContextVar('cfg_certificate_settlement_actor', default=None)
WAITING = ('Awaiting Source ERP Stock', 'Awaiting ERP Settlement')
MODES = ('Create Draft for Review', 'Submit on Operator Confirmation')


def _deny(message):
    frappe.throw(message, frappe.PermissionError)


def _master(run):
    master = frappe.get_doc('CFG Kanban Master', run.kanban_master)
    if (master.control_type != 'Certificate Process' or master.company != run.company
            or master.item_code != run.item_code or master.certificate_process_operation != run.operation
            or not master.active or not cint(master.get('certificate_process_finish_once'))):
        _deny('Enable Finish Once on the same active Certificate Master and Company')
    if run.posting_mode not in MODES or master.certificate_process_posting_mode != run.posting_mode:
        _deny('Certificate posting policy changed; review settlement before continuing')
    return master


def _authorize(run, profile, session):
    """A finished authorization survives logout, but never revoked identity/rights."""
    from cfg_kanban.services import supervisor_bridge as bridge
    from cfg_kanban.services.operator_auth import terminal_user_allowed
    if (not profile.active or not profile.employee or not cint(profile.can_complete)
            or session.development_proxy or session.operator_profile != profile.name
            or session.employee != profile.employee
            or frappe.db.get_value('Employee', profile.employee, 'status') != 'Active'
            or not frappe.db.get_value('User', session.terminal_user, 'enabled')
            or not terminal_user_allowed(session.terminal_user)):
        _deny('The settlement operator, Employee or terminal authority is no longer eligible')
    material.assert_scope(run, profile)
    context = dict(company=run.company, operation=run.operation, workstation=run.get('workstation'))
    bridge._scope(profile, context)
    master = _master(run)
    cycle = frappe.get_doc('CFG Kanban Cycle', run.kanban_cycle)
    if cycle.kanban_master != master.name or cycle.kanban_card != run.kanban_card:
        _deny('Certificate Run, Cycle and Card scope changed')
    documents = [run, master, cycle, frappe.get_doc('Item', run.item_code),
        *[frappe.get_doc('Warehouse', name) for name in {run.source_warehouse, run.output_warehouse}],
        *[frappe.get_doc(material.HU, name) for name in sorted({row.bound_handling_unit
            for row in material.inputs(run) if row.bound_handling_unit and row.status != 'Cancelled'})]]
    needed = ['read', 'create'] + (['write', 'submit'] if run.posting_mode == MODES[1] else [])
    native = (not frappe.db.exists('CFG Kanban Permission Bridge', {'execution_user': session.terminal_user})
        and bridge._company_allowed(run.company, session.terminal_user, 'Stock Entry')
        and all(frappe.has_permission('Stock Entry', right, user=session.terminal_user) for right in needed)
        and all(bridge._company_allowed(run.company, session.terminal_user, doc.doctype)
            and frappe.has_permission(doc.doctype, 'read', doc=doc, user=session.terminal_user) for doc in documents))
    actor = dict(profile=profile, session=session, context=context, source=run, master=None,
                 native=native, executor=session.terminal_user, roles=[], setup=None)
    if not native:
        name = frappe.db.get_value('CFG Kanban Permission Bridge',
            {'company': run.company, 'enabled': 1, 'allow_certificate_settlement': 1}, 'name')
        if not name:
            _deny('Enable Certificate ERP Settlement on this Company Permission Bridge')
        setup = frappe.get_doc('CFG Kanban Permission Bridge', name)
        names = {row.erp_role for row in profile.get('erp_bridge_roles') or [] if row.erp_role}
        active = {name for name in names if not frappe.get_cached_doc('Role', name).disabled}
        roles = permissions.selected_roles(profile.get('erp_bridge_roles') or [], context, active, getdate())
        if not roles:
            _deny('No current mirrored role covers this Certificate Company and operation')
        user = frappe.get_doc('User', setup.execution_user)
        if not user.enabled or user.user_type != 'System User' or user.name in ('Administrator', 'Guest', session.terminal_user):
            _deny('The private Certificate execution user is unavailable')
        actor.update(setup=setup, executor=user.name,
            roles=sorted(set(roles) | (set(frappe.get_roles(session.terminal_user)) & {'All', 'Desk User'})))
        for right in needed:
            bridge.require(actor, 'Stock Entry', right)
    for doc in documents:
        _read(actor, doc)
    return actor


def _read(actor, doc):
    from cfg_kanban.services import supervisor_bridge as bridge
    if not bridge._company_allowed(actor['context']['company'], actor['session'].terminal_user, doc.doctype):
        _deny('Certificate source Company is outside the terminal permissions')
    if actor['native']:
        if not frappe.has_permission(doc.doctype, 'read', doc=doc, user=actor['executor']):
            _deny('Native Read is required for the exact Certificate source: ' + doc.doctype)
    else:
        bridge.require(actor, doc.doctype, 'read', doc)


def _evidence(run):
    """Exclude later binding/status fields, retain exact physical claims and results."""
    return permissions.fingerprint(dict(
        run={key: run.get(key) for key in ('name', 'kanban_cycle', 'kanban_master', 'kanban_card', 'company',
            'item_code', 'stock_uom', 'operation', 'source_warehouse', 'output_warehouse', 'posting_mode',
            'good_qty', 'reject_qty', 'selected_qty', 'result_certificate_set', 'certificate_data_schema_json')},
        inputs=[{key: row.get(key) for key in ('name', 'source_kind', 'source_declaration', 'source_handling_unit',
            'source_progress', 'source_material_run', 'source_snapshot_json', 'source_batch', 'qty', 'released_qty')}
            for row in material.inputs(run)],
        outputs=[{key: row.get(key) for key in ('name', 'tag_code', 'handling_unit', 'output_tag_mode',
            'output_tag_qty_before', 'output_identity_snapshot', 'result_certificate_set', 'output_batch',
            'printed_expiry', 'certificate_data_json')} |
            ({'output_pool': row.output_pool, 'pool_sequence': row.pool_sequence} if row.get('output_pool') else {})
            for row in material.outputs(run)],
        progress=material.progress_allocations(run),
        reports=frappe.get_all(material.PROGRESS, filters={'certificate_process_run': run.name, 'status': ['!=', 'Cancelled']},
            fields=['name', 'sequence', 'good_qty', 'reject_qty', 'input_allocations_json', 'output_group',
                'output_tag_code', 'output_handling_unit', 'output_tag_mode', 'result_certificate_set',
                'output_batch', 'printed_expiry', 'first_output_serial', 'last_output_serial',
                'recorded_on', 'recorded_by_operator', 'operator_session', 'terminal_user',
                'certificate_data_json', 'idempotency_key', 'request_fingerprint'],
            order_by='sequence asc, name asc', limit_page_length=0)))


def _authority(actor, run):
    return dict(version=1, profile=actor['profile'].name, employee=actor['profile'].employee,
        session=actor['session'].name, terminal_user=actor['session'].terminal_user,
        executor=actor['executor'], native=actor['native'], roles=actor['roles'],
        bridge=actor['setup'].name if actor['setup'] else None,
        policy=run.posting_mode, evidence=_evidence(run))


def assert_finished_evidence(run):
    saved = frappe.parse_json(run.settlement_authorization_json or '{}')
    if (not run.get('physical_finished_on') or not run.inputs_closed
            or saved.get('version') != 1 or saved.get('policy') != run.posting_mode
            or saved.get('evidence') != _evidence(run)):
        _deny('Finished Certificate evidence changed; reconcile before ERP settlement')


def finish(run, profile, session):
    if run.get('physical_finished_on'):
        return
    actor = _authorize(run, profile, session)
    material.finalize_input_usage(run)
    material._validate_outputs(run)
    pending = any(row.status == 'Pending ERP' and float(row.qty)-float(row.released_qty or 0) > material.model.EPS
                  for row in material.inputs(run))
    run.db_set(dict(deferred_settlement=1, physical_finished_on=now_datetime(),
        physical_finished_by=profile.employee, physical_finish_session=session.name,
        physical_finish_terminal_user=session.terminal_user,
        settlement_authorization_json=frappe.as_json(_authority(actor, run)),
        settlement_state='Waiting for Source' if pending else 'Queued',
        settlement_message='Physical work finished. Exact source ERP settlement remains required.',
        status=WAITING[0] if pending else WAITING[1]))
    cycle = frappe.get_doc('CFG Kanban Cycle', run.kanban_cycle)
    cycle.db_set(dict(actual_good_qty=run.good_qty, reject_qty=run.reject_qty))
    set_cycle_state(cycle, 'Awaiting ERP Settlement', event_type='Certificate Physical Work Finished',
        reference_doctype=material.RUN, reference_name=run.name)
    if cycle.get('active_owner_assignment'):
        from cfg_kanban.services.job_ownership import close_cycle_ownership
        close_cycle_ownership(cycle, 'Physical certification finished; ERP settlement remains pending')
    if frappe.db.table_exists('CFG Kanban Cycle Role Assignment'):
        from cfg_kanban.services.runtime_roles import close_cycle_role_assignments
        close_cycle_role_assignments(cycle, 'Physical certification finished; ERP settlement remains pending')
    card = material._lock('CFG Kanban Card', run.kanban_card)
    if card.active_cycle != run.kanban_cycle or card.current_state != 'In Production':
        _deny('This Certificate Card no longer owns the physical work being finished')
    transition_card(card, 'Produced', event_type='Certificate Physical Work Finished', cycle=run.kanban_cycle)
    transition_card(card, 'Available', event_type='Certificate Card Released Pending ERP', cycle=run.kanban_cycle)
    card.db_set('active_cycle', None, update_modified=True)
    record('Certificate Deferred Settlement Authorized', card=run.kanban_card, cycle=run.kanban_cycle,
        reference_doctype=material.RUN, reference_name=run.name, operator=profile.employee,
        operator_session=session.name, terminal_user=session.terminal_user,
        payload=dict(policy=run.posting_mode, evidence=_evidence(run)))
    if not pending:
        schedule(run.name)


def schedule(run_name):
    """No Run lock/write in source feedback; preserve its claim -> HU lock order."""
    frappe.db.after_commit.add(lambda: _enqueue_now(run_name))


def _enqueue_now(run_name):
    try:
        frappe.enqueue('cfg_kanban.services.certificate_deferred.execute', queue='short',
            enqueue_after_commit=False, job_name='cfg-certificate-settlement-' + run_name, run_name=run_name)
    except Exception:
        try:
            frappe.log_error(title='Certificate settlement scheduling failed', message=frappe.get_traceback())
        except Exception:
            pass
        # Durable waiting/queued rows are found again by the scheduler.


@contextlib.contextmanager
def _acting(actor):
    original = frappe.session.user
    mark = ACTOR.set(actor)
    try:
        frappe.set_user(actor['executor'])
        yield
    finally:
        ACTOR.reset(mark)
        frappe.set_user(original)


def assert_stock_entry(entry, action):
    """Denial-only mirror checks around the fixed native Repack writer."""
    actor = ACTOR.get()
    if actor is None:
        return
    run = actor['source']
    if (getattr(frappe.local, 'request', None) is not None or frappe.session.user != actor['executor']
            or entry.company != run.company or entry.purpose != 'Repack'
            or entry.cfg_kanban_cycle != run.kanban_cycle or entry.get('work_order')
            or (run.repack_stock_entry and entry.name != run.repack_stock_entry)):
        _deny('Invalid private Certificate Repack execution')
    if actor['native']:
        if not frappe.has_permission('Stock Entry', action, doc=entry, user=actor['executor']):
            _deny('Native ' + action.title() + ' is required for this Repack')
        return
    from cfg_kanban.services import supervisor_bridge as bridge
    from cfg_kanban.services.driver_bridge_permissions import _unchecked_native_default
    parent = frappe.get_meta('Stock Entry')
    bridge.require(actor, 'Stock Entry', action, entry)
    for doc in [entry, *entry.get_all_children()]:
        for field in frappe.get_meta(doc.doctype).fields:
            if field.fieldtype in ('Section Break', 'Column Break', 'Tab Break', 'HTML', 'Button'):
                continue
            value = doc.get(field.fieldname)
            if value in (None, '') or _unchecked_native_default(field, value):
                continue
            bridge.require(actor, doc.doctype, 'create' if action == 'create' else 'write', doc,
                fields=(field.fieldname,), permission_meta=parent)


def _resolve_exceptions(run):
    for row in frappe.get_all('CFG Kanban Exception', filters={'reference_doctype': material.RUN,
            'reference_name': run.name, 'exception_type': 'Certificate ERP Settlement',
            'status': ['in', ['Open', 'Acknowledged']]}, pluck='name'):
        frappe.db.set_value('CFG Kanban Exception', row, dict(status='Resolved', resolved_on=now_datetime(),
            resolved_by=frappe.session.user, resolution='Certificate ERP settlement continued successfully'))


def execute(run_name):
    """Private, fixed-operation worker; never accept browser credentials or payloads."""
    if getattr(frappe.local, 'request', None) is not None:
        _deny('Automatic certification settlement runs only in a private worker')
    run = material._lock(material.RUN, run_name)
    if not run.get('deferred_settlement') or not run.get('physical_finished_on'):
        return
    if run.status in ('Completed', 'Cancelled', 'Exception') or run.get('settlement_state') in ('Draft Prepared', 'Failed'):
        return
    if run.status not in (*WAITING, 'Awaiting ERP Submission') or not run.inputs_closed:
        _deny('The Certificate Run is not physically finished and awaiting settlement')
    attempt = cint(run.settlement_attempts)+1
    frappe.db.savepoint('certificate_deferred_attempt')
    try:
        saved = frappe.parse_json(run.settlement_authorization_json)
        if saved['evidence'] != _evidence(run) or saved['policy'] != run.posting_mode:
            _deny('Finished Certificate evidence changed; Supervisor review is required')
        profile = frappe.get_doc('CFG Kanban Operator Profile', saved['profile'])
        session = frappe.get_doc('CFG Kanban Operator Session', saved['session'])
        if session.terminal_user != saved['terminal_user'] or profile.employee != saved['employee']:
            _deny('The recorded Certificate authorization identity changed')
        actor = _authorize(run, profile, session)
        current = _authority(actor, run)
        if current != saved:
            _deny('Certificate authority or bridge configuration changed; Supervisor review is required')
        with _acting(actor):
            run.db_set(dict(settlement_state='Running', settlement_attempts=attempt,
                settlement_last_attempt_on=now_datetime()))
            if not material.ready(run):
                from cfg_kanban.services.certificate_output_pool import waiting
                output_wait = waiting(run)
                run.db_set(dict(status=WAITING[1] if output_wait else WAITING[0],
                    settlement_state='Queued' if output_wait else 'Waiting for Source',
                    settlement_message=output_wait or 'Waiting for the exact original source Manufacture. Stock remains blocked.'))
            else:
                from cfg_kanban.services import certificate_process as process
                if run.repack_stock_entry:
                    entry = frappe.get_doc('Stock Entry', run.repack_stock_entry)
                else:
                    unbound = frappe.get_all('Stock Entry', filters={'cfg_kanban_cycle': run.kanban_cycle,
                        'purpose': 'Repack', 'docstatus': ['<', 2]}, pluck='name', limit_page_length=2)
                    if unbound:
                        _deny('An unbound Repack already exists for this Cycle; review it before retrying: ' + ', '.join(unbound))
                    entry = material.create_repack(run)
                    run.db_set(dict(repack_stock_entry=entry.name, status='Awaiting ERP Submission'))
                    frappe.db.set_value(material.PROGRESS, {'certificate_process_run': run.name, 'status': 'Recorded'},
                        'repack_stock_entry', entry.name, update_modified=False)
                if run.posting_mode == MODES[1]:
                    if entry.docstatus == 0:
                        assert_stock_entry(entry, 'submit')
                        entry.submit()
                    if entry.docstatus != 1:
                        _deny('ERPNext did not submit the exact Certificate Repack')
                    process.reconcile_certificate_process(run.name)
                    run.reload()
                else:
                    if entry.docstatus != 0:
                        _deny('Review the existing Repack before continuing deferred settlement')
                    run.db_set(dict(settlement_state='Draft Prepared',
                        settlement_message='Repack ' + entry.name + ' is ready for office review. Stock remains blocked until Submit.'))
                record('Certificate Deferred Settlement Result', card=run.kanban_card, cycle=run.kanban_cycle,
                    reference_doctype=material.RUN, reference_name=run.name,
                    operator=profile.employee, operator_session=session.name,
                    payload=dict(state=run.settlement_state, repack=entry.name, executor=actor['executor']))
                _resolve_exceptions(run)
        frappe.db.commit()
    except Exception as error:
        frappe.db.rollback(save_point='certificate_deferred_attempt')
        run.reload()
        message = str(error)[:500] if isinstance(error, (frappe.ValidationError, frappe.PermissionError)) else 'Automatic settlement failed; review the Error Log.'
        run.db_set(dict(settlement_state='Failed', settlement_message=message, settlement_attempts=attempt,
            settlement_last_attempt_on=now_datetime()))
        if not frappe.db.exists('CFG Kanban Exception', {'reference_doctype': material.RUN,
                'reference_name': run.name, 'exception_type': 'Certificate ERP Settlement',
                'status': ['in', ['Open', 'Acknowledged']]}):
            frappe.get_doc(dict(doctype='CFG Kanban Exception', exception_type='Certificate ERP Settlement',
                severity='Error', status='Open', kanban_cycle=run.kanban_cycle, kanban_card=run.kanban_card,
                reference_doctype=material.RUN, reference_name=run.name, raised_on=now_datetime(),
                message=run.name + ': ' + message)).insert(ignore_permissions=True)
        try:
            frappe.log_error(title='Certificate deferred settlement ' + run.name, message=frappe.get_traceback())
        except Exception:
            pass
        frappe.db.commit()


def sweep():
    """Missed-queue recovery; failures require an explicit audited Supervisor retry."""
    if not frappe.db.has_column(material.RUN, 'deferred_settlement'):
        return
    rows = frappe.db.sql("""select r.name from `tabCFG Process Certificate Run` r
        where r.deferred_settlement=1 and r.physical_finished_on is not null
        and r.status in ('Awaiting Source ERP Stock','Awaiting ERP Settlement')
        and r.settlement_state in ('Waiting for Source','Queued')
        and not exists (select 1 from `tabCFG Certificate Input` i where i.certificate_process_run=r.name
            and i.status='Pending ERP' and i.qty-coalesce(i.released_qty,0)>0.000001)
        order by r.physical_finished_on, r.name limit 100""", as_dict=True)
    for row in rows:
        schedule(row.name)


def settlement_access(card_name, operator_session_token):
    from cfg_kanban.services.operator_auth import require_operator
    from cfg_kanban.services.adhoc_tasks import company_allowed
    card = frappe.get_doc('CFG Kanban Card', card_name)
    master = frappe.get_doc('CFG Kanban Master', card.kanban_master)
    if master.control_type != 'Certificate Process':
        _deny('Select a Certificate Process Card')
    profile, session = require_operator(operator_session_token, operation=master.certificate_process_operation)
    from cfg_kanban.services.supervisor_bridge import _company_allowed
    if not company_allowed(profile, master.company) or not _company_allowed(master.company, session.terminal_user, material.RUN):
        _deny('Certificate Company is outside this operator scope')
    supervisor = profile.kanban_role == 'Supervisor' and cint(profile.can_override)
    filters = dict(kanban_card=card.name, kanban_master=master.name, company=master.company, deferred_settlement=1)
    if not supervisor:
        filters['physical_finished_by'] = profile.employee
    return filters, bool(supervisor)


@frappe.whitelist(methods=['POST'])
def get_settlements(card_name, operator_session_token):
    """Compatibility list for older assets; current clients use the paged reader."""
    filters, supervisor = settlement_access(card_name, operator_session_token)
    fields = ['name', 'status', 'settlement_state',
        'settlement_message', 'good_qty', 'reject_qty', 'stock_uom', 'physical_finished_on',
        'physical_finished_by', 'repack_stock_entry']
    rows = frappe.get_all(material.RUN, filters={**filters, 'status': ['not in', ['Completed', 'Cancelled']]},
        fields=fields, order_by='physical_finished_on asc, name asc', limit_page_length=80)
    for row in rows:
        row['can_retry'] = bool(supervisor and row.status in WAITING and row.settlement_state in ('Failed', 'Queued', 'Waiting for Source'))
    return rows


@frappe.whitelist(methods=['POST'])
def get_settlement_page(card_name, operator_session_token, view='Pending', search='',
                        from_date=None, to_date=None, cursor=None, page_size=8):
    from cfg_kanban.services.certificate_settlement_history import page
    return page(card_name, operator_session_token, view, search, from_date, to_date, cursor, page_size)


@frappe.whitelist(methods=['POST'])
def retry_settlement(run_name, reason, event_token, operator_session_token):
    from cfg_kanban.services.operator_auth import require_operator
    run = material._lock(material.RUN, run_name)
    profile, session = require_operator(operator_session_token, 'override', operation=run.operation)
    if profile.kanban_role != 'Supervisor' or not cint(profile.can_override):
        _deny('A scoped Supervisor with Override is required for settlement retry')
    actor = _authorize(run, profile, session)
    reason = str(reason or '').strip()
    if len(reason) < 10 or len(reason) > 2000 or not isinstance(event_token, str) or not 16 <= len(event_token) <= 128:
        _deny('Enter a detailed retry reason and retain the same request token')
    key = canonical_key('certificate-settlement-retry', run.name, profile.employee, event_token)
    previous = frappe.db.get_value('CFG Kanban Event', {'idempotency_key': key}, 'payload_json')
    if previous:
        if frappe.parse_json(previous).get('reason') != reason:
            _deny('A settlement retry token cannot be reused with another reason')
        return dict(queued=True, run=run.name, duplicate=True)
    if (not run.get('deferred_settlement') or not run.get('physical_finished_on') or not run.inputs_closed
            or run.status not in WAITING or run.get('repack_stock_entry')):
        _deny('Review the existing ERP result or controlled recovery before retrying')
    saved = frappe.parse_json(run.settlement_authorization_json)
    if saved['evidence'] != _evidence(run):
        _deny('Finished physical evidence changed; reconcile before authorizing a retry')
    run.db_set(dict(settlement_authorization_json=frappe.as_json(_authority(actor, run)),
        settlement_state='Queued', settlement_message='Supervisor-authorized settlement retry queued.'))
    record('Certificate Settlement Retry Authorized', card=run.kanban_card, cycle=run.kanban_cycle,
        reference_doctype=material.RUN, reference_name=run.name, operator=profile.employee,
        operator_session=session.name, terminal_user=session.terminal_user,
        notes=reason, idempotency_key=key, payload=dict(reason=reason, executor=actor['executor']))
    schedule(run.name)
    return dict(queued=True, run=run.name)
