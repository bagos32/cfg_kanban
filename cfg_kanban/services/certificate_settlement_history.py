"""Scoped, read-only Pending/History browsing; no settlement or audit mutations."""
from datetime import date, datetime, time, timedelta
import json

import frappe

from cfg_kanban.services import certificate_deferred as deferred
from cfg_kanban.services.permission_bridge_model import fingerprint

FIELDS = ('name', 'status', 'settlement_state', 'settlement_message', 'good_qty',
          'reject_qty', 'stock_uom', 'physical_finished_on', 'physical_finished_by', 'repack_stock_entry')
SCOPE_FIELDS = ('kanban_card', 'kanban_master', 'company', 'deferred_settlement', 'physical_finished_by')
TERMINAL = ('Completed', 'Cancelled')
MAX_PAGE = 100


def _date(value):
    if value in (None, ''):
        return None
    try:
        if not isinstance(value, str) or len(value) != 10:
            raise ValueError
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError
        return parsed
    except ValueError:
        frappe.throw('Use YYYY-MM-DD for the physical finish date filter')


def _filters(view, search, from_date, to_date, page_size):
    if view not in ('Pending', 'History'):
        frappe.throw('Choose Pending or History for certificate settlements')
    if not isinstance(search, str) or len(search) > 100:
        frappe.throw('Settlement search must contain at most 100 characters')
    first, last = _date(from_date), _date(to_date)
    if first and last and first > last:
        frappe.throw('Physical Finished From must be on or before Physical Finished To')
    try:
        if isinstance(page_size, bool) or str(page_size) != str(int(page_size)):
            raise ValueError
        size = int(page_size)
        if not 1 <= size <= MAX_PAGE:
            raise ValueError
    except (ValueError, TypeError, OverflowError):
        frappe.throw('Settlement page size must be a whole number from 1 to 100')
    return dict(view=view, search=search.strip(), from_date=first.isoformat() if first else None,
                to_date=last.isoformat() if last else None, page_size=size)


def _cursor(value, scope):
    if value in (None, ''):
        return None
    try:
        if not isinstance(value, str) or len(value) > 1000:
            raise ValueError
        saved = json.loads(value)
        if set(saved) != {'scope', 'finished', 'name'} or saved['scope'] != scope:
            raise ValueError
        if not isinstance(saved['name'], str) or not 1 <= len(saved['name']) <= 140:
            raise ValueError
        finished = datetime.fromisoformat(saved['finished'])
        if finished.tzinfo is not None:
            raise ValueError
        return str(finished), saved['name']
    except (ValueError, TypeError, KeyError):
        frappe.throw('Settlement page changed or is invalid. Refresh the list from its first page.')


def _like(value):
    return '%' + value.replace('!', '!!').replace('%', '!%').replace('_', '!_') + '%'


def page(card_name, operator_session_token, view='Pending', search='',
         from_date=None, to_date=None, cursor=None, page_size=8):
    # Authenticate every page, including count/search; a cursor grants no access.
    access, supervisor = deferred.settlement_access(card_name, operator_session_token)
    query = _filters(view, search, from_date, to_date, page_size)
    scope = fingerprint(dict(access=access, query=query))
    after = _cursor(cursor, scope)
    clauses, params = [], []
    for field in SCOPE_FIELDS:
        if field in access:
            clauses.append('r.`' + field + '`=%s')
            params.append(access[field])
    clauses.append('r.physical_finished_on is not null')
    clauses.append('r.status ' + ('in' if view == 'History' else 'not in') + ' (%s,%s)')
    params.extend(TERMINAL)
    if query['from_date']:
        clauses.append('r.physical_finished_on >= %s')
        params.append(str(datetime.combine(date.fromisoformat(query['from_date']), time.min)))
    if query['to_date']:
        try:
            end = date.fromisoformat(query['to_date']) + timedelta(days=1)
        except OverflowError:
            frappe.throw('Physical Finished To is outside the supported date range')
        clauses.append('r.physical_finished_on < %s')
        params.append(str(datetime.combine(end, time.min)))
    if query['search']:
        clauses.append("(r.name like %s escape '!' or r.repack_stock_entry like %s escape '!' "
            "or r.kanban_cycle like %s escape '!' or exists (select 1 from `tabCFG Certificate Output` o "
            "where o.certificate_process_run=r.name and o.tag_code like %s escape '!'))")
        params.extend([_like(query['search'])] * 4)
    where = ' and '.join(clauses)
    # EXISTS keeps one occurrence per Run even when several output tags match.
    total = frappe.db.sql('select count(*) as total from `tabCFG Process Certificate Run` r where ' + where,
                          tuple(params), as_dict=True)[0].total
    direction, comparison = ('desc', '<') if view == 'History' else ('asc', '>')
    if after:
        where += (' and (r.physical_finished_on ' + comparison + ' %s or '
                  '(r.physical_finished_on=%s and r.name ' + comparison + ' %s))')
        params.extend([after[0], after[0], after[1]])
    columns = ','.join('r.`' + field + '`' for field in FIELDS)
    params.append(query['page_size'] + 1)
    rows = frappe.db.sql('select ' + columns + ' from `tabCFG Process Certificate Run` r where ' + where +
        ' order by r.physical_finished_on ' + direction + ',r.name ' + direction + ' limit %s',
        tuple(params), as_dict=True)
    more = len(rows) > query['page_size']
    rows = rows[:query['page_size']]
    for row in rows:
        row['can_retry'] = bool(view == 'Pending' and supervisor and row.status in deferred.WAITING
            and row.settlement_state in ('Failed', 'Queued', 'Waiting for Source') and not row.repack_stock_entry)
    next_cursor = json.dumps(dict(scope=scope, finished=str(rows[-1].physical_finished_on), name=rows[-1].name),
                             separators=(',', ':')) if more else None
    return dict(rows=rows, total=int(total), has_next=more, next_cursor=next_cursor,
                view=view, filters=query, page_size=query['page_size'])
