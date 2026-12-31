"""Bounded root-connected structural traversal. No business rows escape this module.

The caller must first authorize its root. Hidden Companies remain private topology;
the public projection collapses them and never serializes their identifiers.
"""
from collections import defaultdict, deque
import secrets
from time import monotonic

import frappe

HU = 'CFG Kanban Handling Unit'
TRACE = 'CFG Kanban Material Trace'
LINE = 'CFG Kanban Material Trace Line'
LEDGER = 'CFG Kanban Handling Unit Quantity Ledger'
MAX_NODES = 1000
MAX_EDGES = 5000
MAX_ROWS = 5000
MAX_SECONDS = 5


def selected(doctype, fields, filters=None, *, or_filters=None, limit=MAX_ROWS + 1, order_by='name asc', start=0):
    if not frappe.db.table_exists(doctype):
        return []
    meta = frappe.get_meta(doctype)
    columns = [field for field in fields if field in ('name', 'owner', 'creation', 'modified', 'docstatus',
        'parent', 'parenttype', 'parentfield') or meta.has_field(field)]
    rows = frappe.get_all(doctype, filters=filters or {}, or_filters=or_filters, fields=columns,
                          order_by=order_by, limit_page_length=limit, limit_start=start)
    for row in rows:
        row['doctype'] = doctype
    return rows


def neighbours(names, budget):
    """Only root-frontier IDs enter these fixed queries; never caller SQL/filters."""
    result, limited = [], False
    marks = ','.join(['%s'] * len(names))
    parents = frappe.db.sql('''select distinct line.parent from `tabCFG Kanban Material Trace Line` line
        inner join `tabCFG Kanban Material Trace` trace on trace.name=line.parent
        where line.handling_unit in (''' + marks + ''') and line.status in ('Confirmed','Reversed')
          and trace.status in ('Confirmed','Reversed') order by line.parent limit %s''',
        (*names, MAX_ROWS + 1), as_dict=True)
    limited |= len(parents) > MAX_ROWS
    siblings = selected(LINE, ['name', 'parent', 'direction', 'handling_unit', 'status'],
        {'parent': ['in', [row.parent for row in parents[:MAX_ROWS]]], 'status': ['in', ['Confirmed', 'Reversed']]}) if parents else []
    limited |= len(siblings) > MAX_ROWS
    traces = defaultdict(list)
    for row in siblings[:MAX_ROWS]:
        if row.handling_unit:
            traces[row.parent].append(row)
    frontier = set(names)
    for parent, lines in traces.items():
        inputs = [row for row in lines if row.direction == 'Input']
        outputs = [row for row in lines if row.direction == 'Output']
        # Do not build a Cartesian product unrelated to the current frontier.
        for anchor in lines:
            if anchor.handling_unit not in frontier:
                continue
            for other in outputs if anchor.direction == 'Input' else inputs:
                source, target = (anchor, other) if anchor.direction == 'Input' else (other, anchor)
                if source.handling_unit == target.handling_unit:
                    continue
                result.append(dict(source=source.handling_unit, target=target.handling_unit, kind='trace',
                    evidence=parent, source_line=source.name, target_line=target.name))
                if len(result) >= budget:
                    return result, True
    ledgers = selected(LEDGER, ['name', 'source_handling_unit', 'destination_handling_unit'],
        or_filters=[['source_handling_unit', 'in', names], ['destination_handling_unit', 'in', names]])
    limited |= len(ledgers) > MAX_ROWS
    for row in ledgers[:MAX_ROWS]:
        if row.source_handling_unit and row.destination_handling_unit and row.source_handling_unit != row.destination_handling_unit:
            result.append(dict(source=row.source_handling_unit, target=row.destination_handling_unit,
                               kind='ledger', evidence=row.name))
    units = selected(HU, ['name', 'parent_handling_unit', 'tag_kind'],
        or_filters=[['name', 'in', names], ['parent_handling_unit', 'in', names]])
    limited |= len(units) > MAX_ROWS
    for row in units[:MAX_ROWS]:
        if row.parent_handling_unit:
            result.append(dict(source=row.parent_handling_unit, target=row.name, kind='family', evidence=row.name))
    containers = [row.name for row in units if row.name in frontier and row.tag_kind == 'Reusable Container']
    contents = selected('CFG Kanban Container Content', ['name', 'container_handling_unit', 'content_handling_unit'],
        {'container_handling_unit': ['in', containers], 'state': 'Loaded'}) if containers else []
    limited |= len(contents) > MAX_ROWS
    for row in contents[:MAX_ROWS]:
        result.append(dict(source=row.container_handling_unit, target=row.content_handling_unit,
                           kind='container', evidence=row.name))
    extra, capped = work_order_edges(names, max(1, budget - len(result)))
    result.extend(extra)
    limited |= capped
    extra, capped = certificate_edges(names, max(1, budget - len(result)))
    result.extend(extra)
    limited |= capped
    return result[:budget], limited or len(result) > budget


def work_order_edges(names, budget):
    """Actual recorded draws link WO usage, including separate consumption entries.

    This is WO-scope evidence, not an invented allocation to each output tag.
    Cancelled draws do not create use. Unposted draws are visibly provisional.
    """
    dt = 'CFG Kanban Operation Material Draw'
    units = selected(HU, ['name', 'work_order'], {'name': ['in', names]})
    draws = selected(dt, ['name', 'work_order', 'source_handling_unit'],
        {'source_handling_unit': ['in', names], 'used_qty': ['>', 0], 'status': ['!=', 'Cancelled']})
    work_orders = {row.work_order for row in [*units, *draws] if row.work_order}
    used_lines = selected(LINE, ['parent'], {'handling_unit': ['in', names], 'direction': 'Input',
        'status': ['in', ['Confirmed', 'Reversed']]})
    usage_traces = selected(TRACE, ['name', 'work_order'], {'name': ['in', sorted({row.parent for row in used_lines})],
        'status': ['in', ['Confirmed', 'Reversed']]}) if used_lines else []
    work_orders.update(row.work_order for row in usage_traces if row.work_order)
    if not work_orders:
        return [], False
    inputs = selected(dt, ['name', 'work_order', 'source_handling_unit'],
        {'work_order': ['in', sorted(work_orders)], 'used_qty': ['>', 0], 'status': ['!=', 'Cancelled']})
    traces = selected(TRACE, ['name', 'work_order'], {'work_order': ['in', sorted(work_orders)], 'status': ['in', ['Confirmed', 'Reversed']]})
    by_trace = {row.name: row.work_order for row in traces}
    native_lines = selected(LINE, ['name', 'parent', 'direction', 'handling_unit'],
        {'parent': ['in', sorted(by_trace)], 'status': ['in', ['Confirmed', 'Reversed']]}) if by_trace else []
    manufactured = {row.handling_unit for row in native_lines if row.direction == 'Output' and row.handling_unit}
    orders = {row.name: row for row in selected('Work Order', ['name', 'production_item'], {'name': ['in', sorted(work_orders)]})}
    outputs = [row for row in selected(HU, ['name', 'work_order', 'item_code'], {'work_order': ['in', sorted(work_orders)]})
               if row.name in manufactured and row.work_order in orders and row.item_code == orders[row.work_order].production_item]
    by_order = defaultdict(list)
    for target in outputs[:MAX_ROWS]:
        by_order[target.work_order].append(target)
    result, frontier = [], set(names)
    for source in inputs[:MAX_ROWS]:
        targets = by_order[source.work_order]
        if source.source_handling_unit not in frontier:
            targets = [target for target in targets if target.name in frontier]
        for target in targets:
            if not source.source_handling_unit or source.source_handling_unit == target.name:
                continue
            result.append(dict(source=source.source_handling_unit, target=target.name,
                               kind='work_order', evidence=source.name))
            if len(result) >= budget:
                return result, True
    for source in native_lines:
        if source.direction != 'Input' or not source.handling_unit:
            continue
        targets = by_order[by_trace[source.parent]]
        if source.handling_unit not in frontier:
            targets = [target for target in targets if target.name in frontier]
        for target in targets:
            if source.handling_unit != target.name:
                result.append(dict(source=source.handling_unit, target=target.name, kind='work_order_trace',
                    evidence=source.parent, source_line=source.name))
                if len(result) >= budget:
                    return result, True
    return result, any(len(rows) > MAX_ROWS for rows in (units, draws, inputs, outputs, native_lines, traces, used_lines, usage_traces))


def certificate_edges(names, budget):
    """Only saved Run Inputs/Outputs or exact legacy source/output links."""
    inputs = selected('CFG Certificate Input', ['name', 'certificate_process_run', 'source_handling_unit', 'bound_handling_unit'],
        or_filters=[['source_handling_unit', 'in', names], ['bound_handling_unit', 'in', names]])
    outputs = selected('CFG Certificate Output', ['certificate_process_run', 'handling_unit'],
        {'handling_unit': ['in', names], 'status': ['!=', 'Cancelled']})
    runs = {row.certificate_process_run for row in [*inputs, *outputs] if row.certificate_process_run}
    legacy = selected('CFG Process Certificate Run', ['name', 'source_handling_unit', 'output_handling_unit'],
        {'status': ['!=', 'Cancelled']}, or_filters=[['source_handling_unit', 'in', names], ['output_handling_unit', 'in', names]])
    runs.update(row.name for row in legacy)
    if not runs:
        return [], len(legacy) > MAX_ROWS
    inputs = selected('CFG Certificate Input', ['name', 'certificate_process_run', 'source_handling_unit', 'bound_handling_unit'],
        {'certificate_process_run': ['in', sorted(runs)], 'status': ['!=', 'Cancelled']})
    outputs = selected('CFG Certificate Output', ['certificate_process_run', 'handling_unit'],
        {'certificate_process_run': ['in', sorted(runs)], 'status': ['!=', 'Cancelled']})
    result, frontier, by_run = [], set(names), defaultdict(list)
    for target in outputs[:MAX_ROWS]:
        by_run[target.certificate_process_run].append(target)
    for source in inputs[:MAX_ROWS]:
        origin = source.bound_handling_unit or source.source_handling_unit
        if not origin:
            continue  # Pending declarations are source evidence, never fake HUTs.
        targets = by_run[source.certificate_process_run]
        if origin not in frontier:
            targets = [target for target in targets if target.handling_unit in frontier]
        for target in targets:
            if not target.handling_unit or origin == target.handling_unit:
                continue
            result.append(dict(source=origin, target=target.handling_unit, kind='certificate', evidence=source.certificate_process_run))
            if len(result) >= budget:
                return result, True
    for run in legacy[:MAX_ROWS]:
        if run.source_handling_unit and run.output_handling_unit and run.source_handling_unit != run.output_handling_unit:
            result.append(dict(source=run.source_handling_unit, target=run.output_handling_unit, kind='certificate', evidence=run.name))
    return result[:budget], len(result) > budget or any(len(rows) > MAX_ROWS for rows in (inputs, outputs, legacy))


def walk(root, max_depth=20):
    nodes, edges, seen_edges = {root}, [], set()
    frontier, started, limited = [root], monotonic(), False
    for depth in range(max_depth + 1):
        if not frontier:
            break
        if monotonic() - started > MAX_SECONDS:
            limited = True
            break
        following = []
        for offset in range(0, len(frontier), 50):
            if monotonic() - started > MAX_SECONDS:
                return nodes, edges, True
            found, capped = neighbours(frontier[offset:offset + 50], MAX_EDGES - len(edges))
            limited |= capped
            for edge in found:
                key = (edge['kind'], edge['evidence'], edge['source'], edge['target'])
                if key in seen_edges:
                    continue
                other = edge['target'] if edge['source'] in nodes else edge['source']
                if other not in nodes:
                    if len(nodes) >= MAX_NODES or depth >= max_depth:
                        limited = True
                        continue
                    nodes.add(other)
                    following.append(other)
                seen_edges.add(key)
                edges.append(edge)
                if len(edges) >= MAX_EDGES:
                    limited = True
                    return nodes, edges, limited
        frontier = following
    return nodes, edges, limited


def collapse(nodes, edges, visible):
    """One opaque placeholder per connected hidden segment; no hidden counts/IDs."""
    hidden, adjacent = set(nodes) - set(visible), defaultdict(set)
    for edge in edges:
        a, b = edge['source'], edge['target']
        if a in hidden and b in hidden:
            adjacent[a].add(b)
            adjacent[b].add(a)
    mapping = {name: name for name in visible}
    placeholders = {}
    while hidden:
        first = min(hidden)
        hidden.remove(first)
        queue = [first]
        key = 'restricted-' + secrets.token_hex(12)
        while queue:
            name = queue.pop()
            mapping[name] = key
            for other in adjacent[name]:
                if other in hidden:
                    hidden.remove(other)
                    queue.append(other)
        placeholders[key] = dict(name=key, visible_code='Restricted Company segment', restricted=True)
    return mapping, placeholders


def generations(root, edges):
    forward, backward = defaultdict(set), defaultdict(set)
    for row in edges:
        forward[row['source']].add(row['target'])
        backward[row['target']].add(row['source'])
    def distances(adjacency):
        result, queue = {}, deque([(root, 0)])
        while queue:
            name, depth = queue.popleft()
            for target in adjacency[name]:
                if target != root and target not in result:
                    result[target] = depth + 1
                    queue.append((target, depth + 1))
        return result
    return distances(backward), distances(forward)
