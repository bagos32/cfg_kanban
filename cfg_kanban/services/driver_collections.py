"""Trip-bound old customer return collection through the existing custody/QC intake."""
import frappe
import json
from frappe.utils import now_datetime
from cfg_kanban.services import direct_customer_returns as intake
from cfg_kanban.services.events import record


def context(trip, stop, operator, *, include_inputs=True):
    intake._returns()._require_intake(operator)
    intake._returns()._assert_enabled()
    if trip.state != 'Planned' or trip.get('driver_route_state') not in ('In Progress', 'Completed'):
        frappe.throw('Start the route before collecting an old customer return')
    site = frappe.get_doc('CFG Kanban Customer Scan Point', stop.customer_scan_point) if stop.customer_scan_point else None
    if site:
        site.check_permission('read')
    snapshot=json.loads(trip.driver_route_snapshot_json or '{}')
    vehicle=snapshot.get('vehicle')
    if vehicle:
        warehouse=frappe.get_doc('Warehouse',vehicle);warehouse.check_permission('read')
        if warehouse.company!=trip.company:frappe.throw('Collection lorry belongs to another Company')
    inputs = _scoped_inputs(trip) if include_inputs else {}
    if include_inputs:
        items = item_choices(trip)
        inputs.update(return_item_options=items['items'], return_item_group=items['item_group'])
        if 'return_inputs' in inputs:
            inputs['return_inputs']['Item'] = [row['item_code'] for row in items['items']]
    return dict(company=trip.company, customer=stop.customer, customer_address=stop.customer_address,
        inspection_location=site.return_inspection_location if site else None,
        vehicle_warehouse=vehicle,
        conditions=list(intake._returns().CONDITIONS), **inputs)


def _item_groups():
    """Office-selected catalogue scope, not an operator-supplied permission filter."""
    group = str(frappe.db.get_single_value('CFG Kanban Settings', 'old_return_item_group') or '').strip()
    if not group:
        return '', None
    bounds = frappe.db.get_value('Item Group', group, ['lft', 'rgt'], as_dict=True)
    if not bounds or not bounds.get('lft') or not bounds.get('rgt'):
        frappe.throw('Select a valid Old Customer Return Item Group in CFG Kanban Settings')
    # Only names from the configured subtree are used as an internal Item filter.
    # No Item Group records or arbitrary tree fields are exposed to the operator.
    groups = frappe.get_all('Item Group', filters={'lft': ['>=', bounds.lft],
        'rgt': ['<=', bounds.rgt]}, pluck='name', limit_page_length=0)
    return group, groups


def _native_item_fields():
    from frappe.model import get_permitted_fields
    return set(get_permitted_fields('Item', user=frappe.session.user, permission_type='read'))


def item_choices(trip, search_text=''):
    """Bounded live search across all permitted Items, not a local first-100 list."""
    from cfg_kanban.services.driver_bridge_policy import ACTOR
    from cfg_kanban.services import permission_bridge_model as roles
    actor = ACTOR.get()
    if actor and (actor['trip'].name != trip.name or actor['trip'].company != trip.company
            or getattr(frappe.local, 'request', None) is not None
            or frappe.session.user != actor['setup'].execution_user):
        frappe.throw('Return Items require this Trip private execution context', frappe.PermissionError)
    term = str(search_text or '').strip()
    if len(term) > 140:
        frappe.throw('Search return Items with at most 140 characters')
    group, groups = _item_groups()
    result = dict(items=[], item_group=group, has_more=False)
    meta = frappe.get_meta('Item')
    if (not frappe.permissions.has_permission('Item', 'read', user=frappe.session.user, raise_exception=False)
            or (actor and not roles.allowed(meta.permissions, actor['roles'], 'read'))):
        return result
    # Native field and query permissions retain Administrator, ownership and
    # sharing semantics. Mirrored roles remain an additional private-worker cap.
    if not {'name', 'item_name'}.issubset(_native_item_fields()):
        return result
    name_field = meta.get_field('item_name')
    if actor and name_field and not roles.field_allowed(meta.permissions, actor['roles'], name_field, 'read'):
        return result
    filters = {'disabled': 0, 'has_variants': 0}
    if groups is not None:
        filters['item_group'] = ['in', groups]
    args = dict(fields=['name', 'item_name'], order_by='name asc')
    exact = frappe.get_list('Item', filters=dict(filters, name=term), limit_page_length=1, **args) if term else []
    pattern = '%' + term.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
    matches = frappe.get_list('Item', filters=filters,
        or_filters={'name': ['like', pattern], 'item_name': ['like', pattern]} if term else None,
        limit_page_length=26, **args)
    seen, rows = set(), []
    for row in [*exact, *matches]:
        if row.name not in seen:
            seen.add(row.name)
            rows.append(dict(item_code=row.name, item_name=row.get('item_name') or row.name))
    return dict(result, items=rows[:25], has_more=len(rows) > 25)


def _validate_item_group(values):
    group, groups = _item_groups()
    if groups is None:
        return
    lines = values.get('lines') or []
    lines = frappe.parse_json(lines) if isinstance(lines, str) else lines
    if not isinstance(lines, list):
        frappe.throw('Return lines must be a list of returned Items')
    for row in lines:
        code = row.get('item_code') if isinstance(row, dict) else None
        if not code:
            continue  # The existing intake validates incomplete lines.
        item = frappe.get_doc('Item', code)
        item.check_permission('read')
        if item.get('item_group') not in groups:
            frappe.throw('Select returned Items from the configured Old Customer Return Item Group: ' + group)


def _scoped_inputs(trip):
    """Small read-only suggestion lists inside the existing authorised worker.

    The embedded return inputs must not invoke native Desk Link APIs under the
    terminal login. Typed/scanned values are still checked by the intake service.
    """
    from cfg_kanban.services.driver_bridge_policy import ACTOR
    from cfg_kanban.services import permission_bridge_model as roles
    actor = ACTOR.get()
    if not actor:
        return {}
    if (actor['trip'].name != trip.name or actor['trip'].company != trip.company
            or getattr(frappe.local, 'request', None) is not None
            or frappe.session.user != actor['setup'].execution_user):
        frappe.throw('Return choices require this Trip private execution context', frappe.PermissionError)
    choices = {}
    for doctype in ('Location', 'Batch'):
        meta = frappe.get_meta(doctype)
        choices[doctype] = []
        if (not roles.allowed(meta.permissions, actor['roles'], 'read')
                or not frappe.permissions.has_permission(doctype, 'read',
                    user=actor['setup'].execution_user, raise_exception=False)):
            continue
        filters = {'disabled': 0} if meta.get_field('disabled') else {}
        rows = frappe.get_list(doctype, filters=filters, fields=['name'],
            order_by='name asc', limit_page_length=100)
        choices[doctype] = [row.name for row in rows[:100]]
    return dict(return_inputs=choices,
        return_input_help='Location and Batch suggestions show up to 100 readable names. Type or scan an exact code if it is not listed; Review Collected Return checks current permissions, Company, Item and Batch.')


def preview(trip, stop, values, operator, token):
    source = context(trip, stop, operator, include_inputs=False)
    if values.get('existing_return_case'):
        case=_existing(values['existing_return_case'],source,current=False)
        return dict(company=case.selling_company,customer=case.customer,customer_name=case.customer,inspection_location=case.inspection_location,lines=[r.as_dict() for r in case.lines],existing_return_case=case.name)
    _validate_item_group(values)
    return intake.preview_direct_customer_return(company=source['company'],customer=source['customer'],
        customer_address=source['customer_address'],inspection_location=values.get('inspection_location'),
        customer_return_reason=values.get('customer_return_reason'),lines=values.get('lines'),
        customer_acknowledgement_name=values.get('customer_acknowledgement_name'),operator_session_token=token)


def collect(trip, stop, values, operator, session, token, event_token):
    source = context(trip, stop, operator, include_inputs=False)
    if values.get('existing_return_case'):
        case=_existing(values['existing_return_case'],source,current=True)
        if case.get('collection_key') and case.collection_key!=event_token:
            frappe.throw('This Return Note was already collected; open its recorded trip instead of collecting it twice')
        case.db_set(dict(driver_trip=trip.name,driver_stop_key=stop.stop_key,collection_vehicle_warehouse=source['vehicle_warehouse'],collected_by=operator.employee,collected_on=now_datetime(),collection_key=event_token),update_modified=True)
        record('Existing Customer Return Collected on Driver Trip',return_case=case.name,reference_doctype=trip.doctype,reference_name=trip.name,operator=operator.employee,operator_session=session.name,terminal_user=session.terminal_user)
        return dict(return_case=case.name)
    _validate_item_group(values)
    result = intake.create_direct_customer_return(company=source['company'],customer=source['customer'],
        customer_address=source['customer_address'],inspection_location=values.get('inspection_location'),
        customer_return_reason=values.get('customer_return_reason'),lines=values.get('lines'),
        customer_acknowledgement_name=values.get('customer_acknowledgement_name'),operator_session_token=token,
        event_token=event_token)
    case = frappe.get_doc('CFG Kanban Return Case', result['return_case']['name'],for_update=True)
    if case.get('driver_trip') and (case.driver_trip!=trip.name or case.driver_stop_key!=stop.stop_key):
        frappe.throw('This return intake belongs to another original trip/stop')
    case.db_set(dict(driver_trip=trip.name,driver_stop_key=stop.stop_key,
        collection_vehicle_warehouse=source['vehicle_warehouse'],collected_by=operator.employee,collected_on=now_datetime(),collection_key=event_token,reported_source_reference=str(values.get('reported_source_reference') or '').strip()),update_modified=True)
    record('Old Customer Return Collected on Driver Trip',return_case=case.name,
        reference_doctype=trip.doctype,reference_name=trip.name,operator=operator.employee,
        operator_session=session.name,terminal_user=session.terminal_user,
        notes='Collected into temporary custody; awaiting physical QC receipt. No stock or accounting posting.')
    return dict(return_case=case.name)


def summaries(trip_name):
    # The parent Trip read check is mandatory before calling this projection.
    names = frappe.get_all('CFG Kanban Return Case',filters={'driver_trip':trip_name},pluck='name',
        order_by='claimed_on, name',limit_page_length=0)
    trip=frappe.get_doc('CFG Kanban Delivery Trip',trip_name)
    if trip.get('follow_on_of') or trip.get('follow_on_trip'):
        from cfg_kanban.services.return_custody import cases
        names=[case.name for case in cases(trip)]
    rows=[]
    for name in names:
        case=frappe.get_doc('CFG Kanban Return Case',name);case.check_permission('read')
        rows.append(dict(name=case.name,stop_key=case.driver_stop_key,state=case.state,
            origin_trip=case.driver_trip,custody_trip=case.get('custody_trip') or case.driver_trip,received_on=case.received_on,
            current_vehicle=case.get('custody_vehicle_warehouse') or case.collection_vehicle_warehouse,
            stock_already_owned=bool(case.stock_already_owned),claimed_total_qty=case.claimed_total_qty,
            qc_started_on=case.qc_started_on,qc_completed_on=case.qc_completed_on,
            inspection_location=case.inspection_location,vehicle_warehouse=case.collection_vehicle_warehouse,
            accounting_status=case.accounting_status,disposition_status=case.disposition_status))
    return rows


def _existing(value,source,current=False):
    name=str(value or '').strip()
    if not frappe.db.exists('CFG Kanban Return Case',name):
        name=frappe.db.get_value('CFG Kanban Return Case',{'scan_token':name},'name')
    if not name:frappe.throw('Existing Temporary Return Note was not found')
    case=frappe.get_doc('CFG Kanban Return Case',name,**({'for_update':True} if current else {}));case.check_permission('read')
    if (case.selling_company!=source['company'] or case.customer!=source['customer'] or case.return_flow!='Customer Return for QC' or case.stock_already_owned):
        frappe.throw('Return Note does not match this Company/customer or is company-owned refused stock')
    if case.state!='Awaiting QC Receipt':frappe.throw('Only an unreceived Temporary Return Note can be collected')
    if case.get('driver_trip') or case.get('collection_key'):frappe.throw('This Return Note was already collected or assigned to a collection trip')
    return case
