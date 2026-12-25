"""Exact output-tranche allocation and compatibility; never inventory accounting."""
import json
import math
from copy import deepcopy
from cfg_kanban.services.permission_bridge_model import fingerprint

EPS = 0.000001


def positive(value):
    try:value=float(value)
    except (ValueError,TypeError):raise ValueError('Bundle quantity must be finite and positive')
    if not math.isfinite(value) or value<=EPS:raise ValueError('Bundle quantity must be finite and positive')
    return value


def shared_key(fields):
    # Per-report boundaries may differ. Shared values (including expiry) may not.
    values=[{k:f.get(k) for k in ('key','data_type','target_field','value')}
        for f in fields if f.get('value_scope')=='Shared Value']
    return fingerprint(sorted(values,key=lambda f:str(f['key'])))


def groups(choices):
    result={}
    for row in choices:
        key=shared_key(row.get('fields') or [])
        group=result.setdefault(key,dict(key=key,available_qty=0,sources=[],fields=deepcopy(row.get('fields') or []),expiry_date=row.get('expiry_date')))
        group['available_qty']+=positive(row['available_qty']);group['sources'].append(row)
    return list(result.values())


def plan(choices,qty,group_key=None,source_progress=None):
    qty=positive(qty)
    eligible=groups(choices)
    if source_progress:
        eligible=[dict(key=g['key'],available_qty=positive(r['available_qty']),sources=[r],fields=g['fields'],expiry_date=g['expiry_date'])
            for g in eligible for r in g['sources'] if r['name']==source_progress]
    if group_key:eligible=[g for g in eligible if g['key']==group_key]
    fitting=[g for g in eligible if g['available_qty']+EPS>=qty]
    if not fitting:raise ValueError('No compatible tranche group can supply this quantity; choose another quantity or group')
    if len(fitting)>1:
        return dict(needs_group=True,groups=[{k:g[k] for k in ('key','available_qty','fields','expiry_date')} for g in fitting],sources=[])
    group=fitting[0];remaining=qty;sources=[]
    for row in group['sources']:
        take=min(remaining,positive(row['available_qty']))
        if take>EPS:sources.append(dict(source_progress=row['name'],material_run=row.get('material_run'),qty=take))
        remaining-=take
        if remaining<=EPS:break
    if remaining>EPS:raise ValueError('Tranche availability changed; review the bundle again')
    return dict(needs_group=False,group_key=group['key'],sources=sources,qty=qty,
        remaining_compatible_qty=max(0,group['available_qty']-qty),expiry_date=group['expiry_date'],fields=group['fields'])


def validate_sources(choices,sources,qty):
    if not isinstance(sources,list) or not 1<=len(sources)<=200:raise ValueError('Review one to two hundred exact production tranches')
    known={r['name']:r for r in choices};seen=set();result=[];keys=set()
    for row in sources:
        if not isinstance(row,dict):raise ValueError('Invalid production tranche')
        name=row.get('source_progress');take=positive(row.get('qty'));source=known.get(name)
        if not source or name in seen:raise ValueError('A production tranche is missing, duplicated or no longer available')
        seen.add(name)
        if take>positive(source['available_qty'])+EPS:raise ValueError('A selected tranche was allocated elsewhere; review remaining quantities')
        if row.get('material_run') and row['material_run']!=source.get('material_run'):raise ValueError('The exact Material Run changed; review again')
        keys.add(shared_key(source.get('fields') or []))
        result.append(dict(source_progress=name,material_run=source.get('material_run'),qty=take))
    if len(keys)!=1:raise ValueError('Shared certificate fields or expiry differ; use separate physical bins/tags')
    if abs(sum(r['qty'] for r in result)-positive(qty))>EPS:raise ValueError('Tranche quantities must equal this bundle quantity')
    return result


def increments(row):
    value=row.get('bundle_increments_json')
    if value:
        data=json.loads(value) if isinstance(value,str) else deepcopy(value)
        if not isinstance(data,dict) or data.get('version')!=1 or not isinstance(data.get('increments'),list):raise ValueError('Bundle audit data is invalid; use controlled recovery')
        return deepcopy(data['increments'])
    return [dict(qty=positive(row.get('qty')),legacy=True,sources=[dict(source_progress=row.get('source_progress'),material_run=None,qty=positive(row.get('qty')))])]


def allocations(row):
    amounts={};order=[]
    for step in increments(row):
        sources=step.get('sources') or []
        if abs(sum(positive(s.get('qty')) for s in sources)-positive(step.get('qty')))>EPS:raise ValueError('Bundle source quantities differ from its audit increment')
        for source in sources:
            key=source.get('source_progress')
            if key not in amounts:amounts[key]=dict(source_progress=key,material_run=source.get('material_run'),qty=0);order.append(key)
            old=amounts[key]
            if old['material_run'] and source.get('material_run') and old['material_run']!=source['material_run']:raise ValueError('Progress points to different Material Runs')
            old['material_run']=old['material_run'] or source.get('material_run');old['qty']+=positive(source['qty'])
    result=[amounts[key] for key in order]
    if abs(sum(r['qty'] for r in result)-positive(row.get('qty')))>EPS:raise ValueError('Bundle total differs from its preserved source allocations')
    return result


def used_quantities(declarations):
    result={}
    for row in declarations:
        if row.get('status') in ('Cancelled','Voided'):continue
        for source in allocations(row):
            if source['source_progress']:result[source['source_progress']]=result.get(source['source_progress'],0)+source['qty']
    return result
