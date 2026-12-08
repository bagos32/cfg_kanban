"""Shared resource lifecycle from authoritative fill, QC and gate facts; no writes."""
import math

EPSILON=0.000001
STATUSES=('Available','Reserved for Filling','Filling','Awaiting QC','QC Testing','Awaiting Verification','QC Released',
 'Ready for Consumption','Reserved for Consumption','Packaging Consumption','Empty Confirmation','Cleaning Required','QC Hold',
 'Maintenance Hold','Reconciliation Required','Unavailable')
DEFAULTS={
 'Available':('#2563eb','Ready to fill','Filling',70),
 'Reserved for Filling':('#eab308','Start the selected operation before physical work','Filling',60),
 'Filling':('#eab308','Finish and report filling','Filling',60),
 'Awaiting QC':('#9333ea','Scan resource and start QC','QC',20),
 'QC Testing':('#9333ea','Complete the occupancy QC test','QC',30),
 'Awaiting Verification':('#9333ea','Independent supervisor verification','Supervisor',10),
 'QC Released':('#16a34a','Select for packaging','Packaging',40),
 'Ready for Consumption':('#16a34a','Select for consumption; QC not required','Consuming Operation',40),
 'Reserved for Consumption':('#0d9488','Start the selected consuming operation','Consuming Operation',50),
 'Packaging Consumption':('#0d9488','Report actual withdrawal','Packaging',50),
 'Empty Confirmation':('#f97316','Confirm physically empty','Consuming Operation',25),
 'Cleaning Required':('#f97316','Clean and confirm before refill','Filling',25),
 'QC Hold':('#dc2626','Do not use; authorised QC review','QC / Supervisor',0),
 'Maintenance Hold':('#dc2626','Do not use; maintenance review','Supervisor',0),
 'Reconciliation Required':('#dc2626','Do not use; reconcile production/WIP evidence','Supervisor',0),
 'Unavailable':('#6b7280','Review active configuration and physical identity','Supervisor',5),
}


def number(value,default=0):
    result=float(default if value in (None,'') else value)
    if not math.isfinite(result) or result<0:raise ValueError('Quantities must be finite and non-negative')
    return result


def balance(fill):
    qty,used,out,reserved=(number(fill.get(k))for k in ('qty','used_qty','cleared_qty','reserved_qty'))
    remaining=qty-used-out
    if remaining < -EPSILON or reserved>remaining+EPSILON:raise ValueError('Material occupancy quantities do not balance')
    return dict(filled_qty=qty,withdrawn_qty=used,outflow_qty=out,remaining_qty=max(0,remaining),reserved_qty=reserved)


def qc_released(task):
    return bool(task and task.get('status')=='Completed' and task.get('qc_result') in ('Pass','Conditional Release')
        and (not task.get('verification_required') or task.get('verified_on') and task.get('verified_by') and task.get('verified_by')!=task.get('completed_by'))
        and (task.get('qc_result')!='Conditional Release' or task.get('allow_conditional_release') and task.get('verified_on') and task.get('verified_by') and task.get('verified_by')!=task.get('completed_by')))


def state(resource,occupancy,fill,task,policy,*,unit=None,production_cycle=None,work_order=None,source_execution=None,consuming_execution=None):
    """Readiness never follows a display colour or a Job Card completion flag."""
    if not resource.get('active'):return 'Unavailable','Resource configuration is inactive'
    if unit and (unit.get('identity_state')!='Active' or unit.get('quality_state')!='Released'
            or unit.get('movement_state') in ('Internal Transit','Intercompany Transit','Delivered','Quarantined')):
        return 'Unavailable','Physical identity, quality or movement restriction'
    if resource.get('hold_kind'):return resource.get('hold_kind'),resource.get('hold_reason')or'Controlled resource hold'
    if unit and unit.get('production_resource')!=resource.get('name'):return 'Reconciliation Required','Physical identity mapping requires reconciliation'
    if not occupancy:
        if unit and (unit.get('operation_wip_qty') or unit.get('operation_wip_reserved_qty') or unit.get('movement_state') in ('Loaded','Reserved')):return 'Reconciliation Required','Unowned material or reservation exists on the physical identity'
        return resource.get('readiness_state')or'Empty Confirmation',''
    if occupancy.get('active_resource_key')!=resource.get('name') or occupancy.get('production_resource')!=resource.get('name') or resource.get('current_cycle')!=occupancy.get('name'):return 'Reconciliation Required','Resource occupancy identity requires reconciliation'
    if not fill:return 'Reconciliation Required','Occupancy material evidence is missing'
    if fill.get('name')!=occupancy.get('hopper_fill') or (fill.get('current_handling_unit')or fill.get('handling_unit'))!=resource.get('handling_unit'):
        return 'Reconciliation Required','Fill evidence does not belong to this permanent identity'
    if task and task.get('resource_cycle')!=occupancy.get('name'):return 'Reconciliation Required','QC does not belong to these contents'
    try:qty=balance(fill)
    except (ValueError,TypeError):return 'Reconciliation Required','Material balance requires reconciliation'
    if qty['filled_qty']>number(policy.get('capacity_stock_qty'))+EPSILON:
        return 'Reconciliation Required','Reported material exceeds approved capacity'
    if fill.get('current_handling_unit') and fill.get('current_handling_unit')!=resource.get('handling_unit'):
        return 'Reconciliation Required','Physical resource was changed outside its controlled occupancy'
    if fill.get('current_work_order') and fill.get('current_work_order')!=occupancy.get('work_order'):
        return 'Reconciliation Required','Work Order ownership changed; office reconciliation required'
    if fill.get('status')=='Filling':
        if production_cycle and (production_cycle.get('status') in ('Hold','Cancelled') or production_cycle.get('blocked')):return 'QC Hold','Source Production Cycle is held or cancelled'
        if work_order and (work_order.get('docstatus')!=1 or work_order.get('status') in ('Closed','Completed','Stopped','Cancelled')):return 'Unavailable','Work Order requires controlled recovery'
        return ('Filling' if source_execution and source_execution.get('status') in ('In Progress','Paused') else 'Reserved for Filling'),'Filling operation paused; use its existing resume controls'if source_execution and source_execution.get('status')=='Paused'else''
    if qty['remaining_qty']<=EPSILON:
        if task and task.get('status')not in ('Completed','Disposed'):return 'QC Hold','Record the supervised disposed-material QC disposition before release'
        if policy.get('require_empty_confirmation') and not occupancy.get('empty_confirmed_on'):return 'Empty Confirmation',''
        if policy.get('require_cleaning_before_refill') and not occupancy.get('cleaned_on'):return 'Cleaning Required',''
        return 'Available',''
    if fill.get('status')!='Ready':return 'Reconciliation Required','Positive material requires a valid open fill'
    if production_cycle and (production_cycle.get('status') in ('Hold','Cancelled') or production_cycle.get('blocked')):
        return 'QC Hold','Production Cycle is held or cancelled; its existing gates remain enforced'
    if work_order and (work_order.get('docstatus')!=1 or work_order.get('status') in ('Closed','Completed','Stopped','Cancelled')):
        return 'Unavailable','Work Order requires controlled recovery'
    if policy.get('require_qc_release'):
        if not task:return 'Reconciliation Required','Required occupancy QC evidence is missing'
        if task.get('qc_result')=='Fail' or task.get('status') in ('Blocked','Expired'):
            return 'QC Hold','Failed, held or expired occupancy QC; authorised retest required'
        if task.get('status')=='Awaiting Verification':return 'Awaiting Verification',''
        if not qc_released(task):return ('QC Testing' if task.get('status')=='In Progress' else 'Awaiting QC'),''
    if occupancy.get('active_consuming_run') or qty['reserved_qty']>EPSILON:return ('Packaging Consumption' if consuming_execution and consuming_execution.get('status') in ('In Progress','Paused') else 'Reserved for Consumption'),'Consuming operation paused; use its existing resume controls'if consuming_execution and consuming_execution.get('status')=='Paused'else''
    return ('QC Released' if policy.get('require_qc_release') else 'Ready for Consumption'),''


def percentage(remaining,capacity):
    capacity=number(capacity)
    return 100*number(remaining)/capacity if capacity>0 else None
