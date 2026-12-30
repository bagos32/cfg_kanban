import frappe
from frappe import _
from frappe.utils import cint, flt
from cfg_kanban.services.inventory_report_access import authorize, DRAW, MR_FIELDS


def execute(filters=None):
    scope = authorize(filters)
    filters = scope.filters
    conditions, values = _conditions(filters, scope)
    material_run_join = _material_run_join(scope)
    if filters.display_mode == "Tag Detail":
        data = scope.finalize(_tag_detail_columns(), _tag_detail_data(filters, conditions, values, scope))
        return _tag_detail_columns(), data, scope.message(), None, _tag_detail_summary(data)

    columns = _columns()

    having = ""
    if not cint(filters.include_zero_balance):
        having = "having abs(sum(hu.current_qty)) > 0.000001 or abs(sum(hu.reserved_qty)) > 0.000001"

    data = [] if filters.certificate_posting_status not in (None, "", "ERP Posted") or filters.inventory_control_mode == "Operation WIP" or filters.operation_hopper else frappe.db.sql(
        f"""
        select
            hu.inventory_company as company,
            hu.current_warehouse as warehouse,
            hu.item_code,
            max(item.item_name) as item_name,
            hu.stock_uom,
            hu.process_certificate_set,
            max(pcs.set_name) as certificate_set_name,
            max(pcs.member_codes) as certificate_codes,
            'ERP Posted' as certificate_posting_status,
            0 as pending_certificate_qty,
            0 as pending_tag_count,
            case when coalesce(item.is_stock_item, 0) = 1
                 then 'ERP Stock' else 'Kanban Operational Inventory' end
                 as inventory_control_mode,
            count(hu.name) as tag_count,
            sum(hu.current_qty) as total_qty,
            sum(hu.reserved_qty) as reserved_qty,
            sum(hu.available_qty) as available_qty,
            sum(coalesce(mr.remaining_qty, 0)) as material_run_reserved_qty,
            max(coalesce(mr.read_incomplete, 0)) as _mr_unavailable,
            sum(coalesce(mr.pending_used_qty, 0)) as material_run_pending_consumed_qty,
            sum(greatest(hu.current_qty - coalesce(mr.pending_used_qty, 0), 0)) as operational_qty,
            sum(greatest(hu.available_qty - coalesce(mr.additional_reserved_qty, 0), 0)) as operational_available_qty,
            sum(case when hu.quality_state = 'Released' then hu.available_qty else 0 end)
                as released_available_qty,
            sum(case when hu.quality_state in ('Hold', 'Quarantined', 'Rejected')
                     then hu.current_qty else 0 end) as restricted_qty,
            max(hu.last_reconciled_on) as last_reconciled_on
        from `tabCFG Kanban Handling Unit` hu
        {material_run_join}
        left join `tabItem` item on item.name = hu.item_code
        left join `tabCFG Process Certificate Set` pcs
          on pcs.name = hu.process_certificate_set
        where {' and '.join(conditions)}
        group by hu.inventory_company, hu.current_warehouse, hu.item_code,
                 hu.stock_uom, hu.process_certificate_set,
                 coalesce(item.is_stock_item, 0)
        {having}
        order by hu.inventory_company, hu.current_warehouse, hu.item_code, hu.stock_uom
        """,
        values,
        as_dict=True,
    )
    for row in data:
        _material_visibility(row, scope)
        if row.inventory_control_mode != "ERP Stock" or not row.warehouse:
            row["erp_actual_qty"] = None
            row["all_active_tagged_qty"] = row.total_qty
            row["untagged_erp_qty"] = None
            row["tagged_excess_qty"] = None
            continue
        _erp_comparison(row, scope)
    data.extend(_pending_summary_rows(filters, scope))
    data.extend(_operation_wip_rows(filters, scope))
    data = scope.finalize(columns, data)
    return columns, data, scope.message(), None, _summary(data)



def _material_run_join(scope):
    """Use the same reservation boundary as Material Run allocation.

    Used quantities stay pending until ERP submission. Draft Material Trace already
    reserves its used quantity on the HU; subtract only remaining_qty in that case.
    Bound/Cancelled draws contribute nothing because ERP has settled/released them.
    """
    if not frappe.db.table_exists("CFG Kanban Operation Material Draw"):
        return """left join (select null as source_handling_unit, 0 as remaining_qty,
                  0 as pending_used_qty, 0 as additional_reserved_qty, 0 as read_incomplete) mr on 1=0"""
    readable = scope.source(DRAW)
    if not readable:
        return """left join (select 0 as remaining_qty, 0 as pending_used_qty,
                  0 as additional_reserved_qty, 1 as read_incomplete) mr on 1=1"""
    return f"""
        left join (
            select source_handling_unit,
                   sum(case when name in ({readable}) then remaining_qty else 0 end) as remaining_qty,
                   sum(case when name in ({readable}) then used_qty else 0 end) as pending_used_qty,
                   max(case when name in ({readable}) then 0 else 1 end) as read_incomplete,
                   sum(case when name not in ({readable}) then 0
                            when ifnull(material_trace, '') = '' then (used_qty + remaining_qty)
                            else remaining_qty end) as additional_reserved_qty
            from `tabCFG Kanban Operation Material Draw`
            where status in ('Open', 'Partially Used', 'Carry Forward', 'Used')
              and source_handling_unit in (select hu.name from `tabCFG Kanban Handling Unit` hu
                  where {' and '.join(scope.posted())})
            group by source_handling_unit
        ) mr on mr.source_handling_unit=hu.name
    """


def _conditions(filters, scope):
    conditions = [
        "hu.tag_kind != 'Reusable Container'",
        "hu.identity_state = 'Active'",
        "coalesce(hu.item_code, '') != ''",
        "coalesce(hu.inventory_company, '') != ''",
        "coalesce(hu.stock_uom, '') != ''",
    ]
    conditions.extend(scope.posted())
    values = {}

    for filter_name, column in (
        ("company", "hu.inventory_company"),
        ("warehouse", "hu.current_warehouse"),
        ("item_code", "hu.item_code"),
        ("stock_uom", "hu.stock_uom"),
        ("quality_state", "hu.quality_state"),
        ("process_certificate_set", "hu.process_certificate_set"),
    ):
        if filters.get(filter_name):
            conditions.append(f"{column} = %({filter_name})s")
            values[filter_name] = filters.get(filter_name)

    if filters.inventory_control_mode == "Kanban Operational Inventory":
        conditions.append("coalesce(item.is_stock_item, 0) = 0")
    elif filters.inventory_control_mode == "ERP Stock":
        conditions.append("coalesce(item.is_stock_item, 0) = 1")
    return conditions, values


def _tag_detail_data(filters, conditions, values, scope):
    material_run_join = _material_run_join(scope)
    conditions = list(conditions) + [scope.member('hu.physical_container', 'CFG Kanban Handling Unit', blank=True,
        extra=('handling_unit_id', 'container_reference', 'short_description'))]
    if not cint(filters.include_zero_balance):
        conditions.append(
            "(abs(hu.current_qty) > 0.000001 or abs(hu.reserved_qty) > 0.000001)"
        )
    data = [] if filters.certificate_posting_status not in (None, "", "ERP Posted") or filters.inventory_control_mode == "Operation WIP" or filters.operation_hopper else frappe.db.sql(
        f"""
        select
            hu.name as handling_unit,
            hu.handling_unit_id,
            case
                when coalesce(hu.virtual_content, 0) = 1 and hu.physical_container is not null
                    then coalesce(
                        nullif(pc.container_reference, ''),
                        nullif(pc.short_description, ''),
                        pc.handling_unit_id
                    )
                else coalesce(nullif(hu.container_reference, ''), hu.handling_unit_id)
            end as container_tag_label,
            hu.physical_container,
            case
                when coalesce(hu.virtual_content, 0) = 1 and hu.physical_container is not null
                    then pc.handling_unit_id
                else hu.handling_unit_id
            end as physical_scan_code,
            hu.tag_kind,
            hu.inventory_company as company,
            hu.current_warehouse as warehouse,
            hu.item_code,
            item.item_name,
            hu.stock_uom,
            case when coalesce(item.is_stock_item, 0) = 1
                 then 'ERP Stock' else 'Kanban Operational Inventory' end
                 as inventory_control_mode,
            hu.batch_no,
            hu.expiry_date,
            hu.inherited_certificate_data_json,
            hu.process_certificate_set,
            pcs.set_name as certificate_set_name,
            pcs.member_codes as certificate_codes,
            'ERP Posted' as certificate_posting_status,
            0 as pending_certificate_qty,
            hu.quality_state,
            hu.movement_state,
            hu.current_qty,
            hu.reserved_qty,
            hu.available_qty,
            coalesce(mr.remaining_qty, 0) as material_run_reserved_qty,
            coalesce(mr.read_incomplete, 0) as _mr_unavailable,
            coalesce(mr.pending_used_qty, 0) as material_run_pending_consumed_qty,
            greatest(hu.current_qty - coalesce(mr.pending_used_qty, 0), 0) as operational_qty,
            greatest(hu.available_qty - coalesce(mr.additional_reserved_qty, 0), 0) as operational_available_qty,
            hu.physical_custodian,
            hu.source_location,
            hu.destination_location,
            hu.last_reconciled_on,
            hu.last_scan_time
        from `tabCFG Kanban Handling Unit` hu
        {material_run_join}
        left join `tabItem` item on item.name = hu.item_code
        left join `tabCFG Kanban Handling Unit` pc on pc.name = hu.physical_container
        left join `tabCFG Process Certificate Set` pcs
          on pcs.name = hu.process_certificate_set
        where {' and '.join(conditions)}
        order by hu.inventory_company, hu.current_warehouse, hu.item_code,
                 hu.stock_uom, hu.handling_unit_id
        """,
        values,
        as_dict=True,
    )
    pending = _pending_tag_rows(filters, scope)
    for row in data:
        _material_visibility(row, scope)
        if row.get('inherited_certificate_data_json'):
            from cfg_kanban.services.finished_certificate_data import summary
            fields = summary(row.inherited_certificate_data_json)['fields']
            row['inherited_certificate_fields'] = '; '.join(
                field['label'] + ': ' + (str(field.get('value')) if field['value_scope'] == 'Shared Value'
                    else ', '.join(str(report['value']) for report in field.get('reports', []))) for field in fields)
        row.pop('inherited_certificate_data_json', None)
    existing = {row.handling_unit: row for row in data if row.handling_unit}
    for row in pending:
        if row.handling_unit and row.handling_unit in existing:
            base = existing[row.handling_unit]
            base.pending_certificate_qty = flt(base.pending_certificate_qty) + flt(
                row.pending_certificate_qty
            )
            base.pending_result_certificate_set = row.pending_result_certificate_set
            base.pending_certificate_set_name = row.pending_certificate_set_name
            base.pending_certificate_codes = row.pending_certificate_codes
            base.certificate_posting_status = "ERP Posted + Pending ERP Consolidation"
        else:
            data.append(row)
    if filters.certificate_posting_status:
        wanted = filters.certificate_posting_status
        data = [row for row in data if wanted in (row.certificate_posting_status or "")]
    data.extend(_operation_wip_rows(filters, scope))
    return data


def _pending_summary_rows(filters, scope):
    if filters.certificate_posting_status == 'ERP Posted' or filters.quality_state:
        return []
    if filters.inventory_control_mode == "Operation WIP" or filters.certificate_posting_status == "Operation WIP" or filters.operation_hopper:
        return []
    if not frappe.db.table_exists("CFG Certificate Process Progress"):
        return []
    conditions, values = _pending_conditions(filters, scope)
    return frappe.db.sql(
        f"""
        select
            p.company,
            run.output_warehouse as warehouse,
            p.item_code,
            max(item.item_name) as item_name,
            p.stock_uom,
            p.result_certificate_set as process_certificate_set,
            max(pcs.set_name) as certificate_set_name,
            max(pcs.member_codes) as certificate_codes,
            case when coalesce(item.is_stock_item, 0) = 1
                 then 'ERP Stock' else 'Kanban Operational Inventory' end
                 as inventory_control_mode,
            'Pending ERP Consolidation' as certificate_posting_status,
            0 as tag_count,
            count(distinct p.output_tag_code) as pending_tag_count,
            0 as total_qty,
            0 as material_run_reserved_qty,
            0 as material_run_pending_consumed_qty,
            0 as operational_qty,
            0 as operational_available_qty,
            0 as reserved_qty,
            0 as available_qty,
            0 as released_available_qty,
            0 as restricted_qty,
            sum(p.good_qty) as pending_certificate_qty,
            null as erp_actual_qty,
            null as all_active_tagged_qty,
            null as untagged_erp_qty,
            null as tagged_excess_qty,
            max(p.recorded_on) as last_reconciled_on
        from `tabCFG Certificate Process Progress` p
        inner join `tabCFG Process Certificate Run` run
          on run.name = p.certificate_process_run
        left join `tabItem` item on item.name = p.item_code
        left join `tabCFG Process Certificate Set` pcs
          on pcs.name = p.result_certificate_set
        where {' and '.join(conditions)}
        group by p.company, run.output_warehouse, p.item_code, p.stock_uom,
                 p.result_certificate_set, coalesce(item.is_stock_item, 0)
        order by p.company, run.output_warehouse, p.item_code, p.stock_uom
        """,
        values,
        as_dict=True,
    )


def _pending_tag_rows(filters, scope):
    if filters.certificate_posting_status == 'ERP Posted' or filters.quality_state:
        return []
    if filters.inventory_control_mode == "Operation WIP" or filters.certificate_posting_status == "Operation WIP" or filters.operation_hopper:
        return []
    if not frappe.db.table_exists("CFG Certificate Process Progress"):
        return []
    conditions, values = _pending_conditions(filters, scope)
    return frappe.db.sql(
        f"""
        select
            p.output_handling_unit as handling_unit,
            p.output_tag_code as handling_unit_id,
            p.output_tag_code as container_tag_label,
            null as physical_container,
            p.output_tag_code as physical_scan_code,
            case when p.output_handling_unit is null then 'Pending Stock Tag'
                 else 'Existing Stock Tag' end as tag_kind,
            p.company,
            run.output_warehouse as warehouse,
            p.item_code,
            max(item.item_name) as item_name,
            p.stock_uom,
            case when coalesce(item.is_stock_item, 0) = 1
                 then 'ERP Stock' else 'Kanban Operational Inventory' end
                 as inventory_control_mode,
            p.output_batch as batch_no,
            null as process_certificate_set,
            null as certificate_set_name,
            null as certificate_codes,
            p.result_certificate_set as pending_result_certificate_set,
            max(pcs.set_name) as pending_certificate_set_name,
            max(pcs.member_codes) as pending_certificate_codes,
            'Pending ERP Consolidation' as certificate_posting_status,
            sum(p.good_qty) as pending_certificate_qty,
            0 as current_qty,
            0 as material_run_reserved_qty,
            0 as material_run_pending_consumed_qty,
            0 as operational_qty,
            0 as operational_available_qty,
            0 as reserved_qty,
            0 as available_qty,
            'Pending ERP' as quality_state,
            'Pending ERP Consolidation' as movement_state,
            null as physical_custodian,
            p.source_handling_unit as source_location,
            p.output_tag_code as destination_location,
            max(p.recorded_on) as last_reconciled_on,
            max(p.recorded_on) as last_scan_time
        from `tabCFG Certificate Process Progress` p
        inner join `tabCFG Process Certificate Run` run
          on run.name = p.certificate_process_run
        left join `tabItem` item on item.name = p.item_code
        left join `tabCFG Process Certificate Set` pcs
          on pcs.name = p.result_certificate_set
        where {' and '.join(conditions)}
        group by p.output_handling_unit, p.output_tag_code, p.company,
                 run.output_warehouse, p.item_code, p.stock_uom, p.output_batch,
                 p.result_certificate_set, p.source_handling_unit,
                 coalesce(item.is_stock_item, 0)
        order by max(p.recorded_on) desc
        """,
        values,
        as_dict=True,
    )


def _pending_conditions(filters, scope):
    conditions = ["p.status = 'Recorded'"]
    conditions.extend(scope.pending())
    values = {}
    for filter_name, column in (
        ("company", "p.company"),
        ("warehouse", "run.output_warehouse"),
        ("item_code", "p.item_code"),
        ("stock_uom", "p.stock_uom"),
        ("process_certificate_set", "p.result_certificate_set"),
    ):
        if filters.get(filter_name):
            conditions.append(f"{column} = %({filter_name})s")
            values[filter_name] = filters.get(filter_name)
    if filters.inventory_control_mode == "Kanban Operational Inventory":
        conditions.append("coalesce(item.is_stock_item, 0) = 0")
    elif filters.inventory_control_mode == "ERP Stock":
        conditions.append("coalesce(item.is_stock_item, 0) = 1")
    if filters.certificate_posting_status == "ERP Posted":
        conditions.append("1 = 0")
    if filters.quality_state:
        conditions.append("1 = 0")
    return conditions, values


def _columns():
    return _wip_columns() + [
        {"label": _("Company"), "fieldname": "company", "fieldtype": "Link", "options": "Company", "width": 170},
        {"label": _("Warehouse"), "fieldname": "warehouse", "fieldtype": "Link", "options": "Warehouse", "width": 190},
        {"label": _("Item"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 150},
        {"label": _("Item Name"), "fieldname": "item_name", "width": 220},
        {"label": _("UOM"), "fieldname": "stock_uom", "fieldtype": "Link", "options": "UOM", "width": 85},
        {"label": _("Inventory Control"), "fieldname": "inventory_control_mode", "width": 190},
        {"label": _("Process Certificate Set"), "fieldname": "process_certificate_set", "fieldtype": "Link", "options": "CFG Process Certificate Set", "width": 175},
        {"label": _("Certificate Set Name"), "fieldname": "certificate_set_name", "width": 180},
        {"label": _("Certificate Codes"), "fieldname": "certificate_codes", "width": 200},
        {"label": _("Certificate Posting"), "fieldname": "certificate_posting_status", "width": 175},
        {"label": _("Active Tags"), "fieldname": "tag_count", "fieldtype": "Int", "width": 95},
        {"label": _("Pending Output Tags"), "fieldname": "pending_tag_count", "fieldtype": "Int", "width": 135},
        {"label": _("Pending Certificate Qty"), "fieldname": "pending_certificate_qty", "fieldtype": "Float", "width": 155},
        {"label": _("ERP Actual Qty"), "fieldname": "erp_actual_qty", "fieldtype": "Float", "width": 120},
        {"label": _("All Active Tagged"), "fieldname": "all_active_tagged_qty", "fieldtype": "Float", "width": 130},
        {"label": _("Untagged ERP Qty"), "fieldname": "untagged_erp_qty", "fieldtype": "Float", "width": 130},
        {"label": _("Tagged Excess"), "fieldname": "tagged_excess_qty", "fieldtype": "Float", "width": 110},
        {"label": _("Total Quantity"), "fieldname": "total_qty", "fieldtype": "Float", "width": 125},
        {"label": _("Reserved Quantity"), "fieldname": "reserved_qty", "fieldtype": "Float", "width": 135},
        {"label": _("Available Quantity"), "fieldname": "available_qty", "fieldtype": "Float", "width": 135},
        {"label": _("Material Run Reserved"), "fieldname": "material_run_reserved_qty", "fieldtype": "Float", "width": 155},
        {"label": _("Consumed Pending ERP"), "fieldname": "material_run_pending_consumed_qty", "fieldtype": "Float", "width": 165},
        {"label": _("Operational Remaining"), "fieldname": "operational_qty", "fieldtype": "Float", "width": 165},
        {"label": _("Operationally Available"), "fieldname": "operational_available_qty", "fieldtype": "Float", "width": 170},
        {"label": _("Released Available"), "fieldname": "released_available_qty", "fieldtype": "Float", "width": 135},
        {"label": _("Hold / Restricted"), "fieldname": "restricted_qty", "fieldtype": "Float", "width": 125},
        {"label": _("Last Reconciled"), "fieldname": "last_reconciled_on", "fieldtype": "Datetime", "width": 155},
    ]


def _tag_detail_columns():
    return _wip_columns() + [
        {"label": _("Container / Tag Label"), "fieldname": "container_tag_label", "width": 180},
        {"label": _("Physical Scan Code"), "fieldname": "physical_scan_code", "width": 155},
        {"label": _("Physical Container"), "fieldname": "physical_container", "fieldtype": "Link", "options": "CFG Kanban Handling Unit", "width": 145},
        {"label": _("Handling Unit"), "fieldname": "handling_unit", "fieldtype": "Link", "options": "CFG Kanban Handling Unit", "width": 145},
        {"label": _("Audit Identity Code"), "fieldname": "handling_unit_id", "width": 155},
        {"label": _("Tag Kind"), "fieldname": "tag_kind", "width": 125},
        {"label": _("Company"), "fieldname": "company", "fieldtype": "Link", "options": "Company", "width": 170},
        {"label": _("Warehouse / Place"), "fieldname": "warehouse", "fieldtype": "Link", "options": "Warehouse", "width": 190},
        {"label": _("Item"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 145},
        {"label": _("Item Name"), "fieldname": "item_name", "width": 190},
        {"label": _("Batch"), "fieldname": "batch_no", "fieldtype": "Link", "options": "Batch", "width": 125},
        {"label": _("Expiry"), "fieldname": "expiry_date", "fieldtype": "Date", "width": 105},
        {"label": _("Inherited Certificate Fields"), "fieldname": "inherited_certificate_fields", "width": 240},
        {"label": _("UOM"), "fieldname": "stock_uom", "fieldtype": "Link", "options": "UOM", "width": 80},
        {"label": _("Posted Certificate Set"), "fieldname": "process_certificate_set", "fieldtype": "Link", "options": "CFG Process Certificate Set", "width": 175},
        {"label": _("Posted Certificate Name"), "fieldname": "certificate_set_name", "width": 175},
        {"label": _("Posted Certificate Codes"), "fieldname": "certificate_codes", "width": 190},
        {"label": _("Pending Certificate Set"), "fieldname": "pending_result_certificate_set", "fieldtype": "Link", "options": "CFG Process Certificate Set", "width": 180},
        {"label": _("Pending Certificate Name"), "fieldname": "pending_certificate_set_name", "width": 180},
        {"label": _("Pending Certificate Codes"), "fieldname": "pending_certificate_codes", "width": 195},
        {"label": _("Certificate Posting"), "fieldname": "certificate_posting_status", "width": 185},
        {"label": _("Pending Certificate Qty"), "fieldname": "pending_certificate_qty", "fieldtype": "Float", "width": 155},
        {"label": _("Current Qty"), "fieldname": "current_qty", "fieldtype": "Float", "width": 105},
        {"label": _("Reserved Qty"), "fieldname": "reserved_qty", "fieldtype": "Float", "width": 105},
        {"label": _("Available Qty"), "fieldname": "available_qty", "fieldtype": "Float", "width": 105},
        {"label": _("Material Run Reserved"), "fieldname": "material_run_reserved_qty", "fieldtype": "Float", "width": 155},
        {"label": _("Consumed Pending ERP"), "fieldname": "material_run_pending_consumed_qty", "fieldtype": "Float", "width": 165},
        {"label": _("Operational Remaining"), "fieldname": "operational_qty", "fieldtype": "Float", "width": 165},
        {"label": _("Operationally Available"), "fieldname": "operational_available_qty", "fieldtype": "Float", "width": 170},
        {"label": _("Quality"), "fieldname": "quality_state", "width": 100},
        {"label": _("Movement State"), "fieldname": "movement_state", "width": 125},
        {"label": _("Custodian / Vehicle"), "fieldname": "physical_custodian", "width": 150},
        {"label": _("Immediate Source"), "fieldname": "source_location", "width": 145},
        {"label": _("Immediate Destination"), "fieldname": "destination_location", "width": 155},
        {"label": _("Last Reconciled"), "fieldname": "last_reconciled_on", "fieldtype": "Datetime", "width": 155},
        {"label": _("Last Scanned"), "fieldname": "last_scan_time", "fieldtype": "Datetime", "width": 155},
    ]


def _summary(data):
    wip_cards = _operation_wip_summary(data)
    data = [row for row in data if row.get("certificate_posting_status") != "Operation WIP"]
    tag_count = sum(int(row.tag_count or 0) for row in data)
    pending_tag_count = sum(int(row.pending_tag_count or 0) for row in data)
    summary = [
        {"value": tag_count, "label": _("ERP-Posted Tags Included"), "datatype": "Int"},
        {"value": pending_tag_count, "label": _("Pending Certificate Output Tags"), "datatype": "Int", "indicator": "Orange"},
    ]
    uoms = {row.stock_uom for row in data if row.stock_uom}
    if len(uoms) == 1:
        uom = next(iter(uoms))
        for fieldname, label, indicator in (
            ("total_qty", _("Combined Total"), "Blue"),
            ("reserved_qty", _("Combined Reserved"), "Orange"),
            ("available_qty", _("Combined Available"), "Green"),
            ("material_run_reserved_qty", _("Material Run Reserved"), "Orange"),
            ("material_run_pending_consumed_qty", _("Consumed Pending ERP"), "Orange"),
            ("operational_qty", _("Operational Remaining"), "Blue"),
            ("operational_available_qty", _("Operationally Available"), "Green"),
        ):
            if any(row.get(fieldname) is None for row in data):
                continue
            summary.append({
                "value": sum(flt(row.get(fieldname)) for row in data),
                "label": f"{label} ({uom})",
                "datatype": "Float",
                "indicator": indicator,
            })
        summary.append({
            "value": sum(flt(row.get("pending_certificate_qty")) for row in data),
            "label": f"{_('Pending Certificate Qty')} ({uom})",
            "datatype": "Float",
            "indicator": "Orange",
        })
    return summary + wip_cards


def _tag_detail_summary(data):
    wip_cards = _operation_wip_summary(data)
    data = [row for row in data if row.get("certificate_posting_status") != "Operation WIP"]
    posted_count = sum(1 for row in data if flt(row.current_qty) or row.handling_unit)
    pending_count = sum(1 for row in data if flt(row.pending_certificate_qty))
    summary = [
        {"value": posted_count, "label": _("Posted Tags Listed"), "datatype": "Int"},
        {"value": pending_count, "label": _("Pending Certificate Tags"), "datatype": "Int", "indicator": "Orange"},
    ]
    uoms = {row.stock_uom for row in data if row.stock_uom}
    if len(uoms) == 1:
        uom = next(iter(uoms))
        for fieldname, label, indicator in (
            ("current_qty", _("Listed Total"), "Blue"),
            ("reserved_qty", _("Listed Reserved"), "Orange"),
            ("available_qty", _("Listed Available"), "Green"),
            ("material_run_reserved_qty", _("Material Run Reserved"), "Orange"),
            ("material_run_pending_consumed_qty", _("Consumed Pending ERP"), "Orange"),
            ("operational_qty", _("Operational Remaining"), "Blue"),
            ("operational_available_qty", _("Operationally Available"), "Green"),
        ):
            if any(row.get(fieldname) is None for row in data):
                continue
            summary.append({
                "value": sum(flt(row.get(fieldname)) for row in data),
                "label": f"{label} ({uom})",
                "datatype": "Float",
                "indicator": indicator,
            })
        summary.append({
            "value": sum(flt(row.get("pending_certificate_qty")) for row in data),
            "label": f"{_('Pending Certificate Qty')} ({uom})",
            "datatype": "Float",
            "indicator": "Orange",
        })
    return summary + wip_cards


def _operation_wip_rows(filters, scope):
    if not frappe.db.table_exists("CFG Kanban Operation Hopper Fill"):
        return []
    from cfg_kanban.services.hopper_inventory import report_rows
    return report_rows(filters, scope=scope)


def _material_visibility(row, scope):
    if row.pop('_mr_unavailable', 0):
        for name in MR_FIELDS:
            row[name] = None
        scope.warnings.add('Material Run figures are unavailable because complete reservation Read access could not be established.')


def _erp_comparison(row, scope):
    for name in ('erp_actual_qty', 'all_active_tagged_qty', 'untagged_erp_qty', 'tagged_excess_qty'):
        row[name] = None
    bins = scope.source('Bin')
    if not bins:
        return
    balances = frappe.db.sql('select actual_qty from `tabBin` where item_code=%s and warehouse=%s '
        'and name in (' + bins + ')', (row.item_code, row.warehouse), as_dict=True)
    if len(balances) != 1 or balances[0].actual_qty is None:
        scope.warnings.add('ERP comparison is unavailable because a unique readable Bin balance was not found.')
        return
    row.erp_actual_qty = erp_qty = flt(balances[0].actual_qty)
    comparison = frappe.db.sql('''select coalesce(sum(case when name in (''' + scope.hu_sql + ''') then current_qty else 0 end),0) as qty,
        sum(case when name in (''' + scope.hu_sql + ''') then 0 else 1 end) as unreadable
        from `tabCFG Kanban Handling Unit`
        where inventory_company=%s and current_warehouse=%s and item_code=%s
          and tag_kind!='Reusable Container' and identity_state='Active' ''',
        (row.company, row.warehouse, row.item_code), as_dict=True)[0]
    if comparison.unreadable:
        scope.warnings.add('Tagged-versus-ERP comparison is unavailable because tag visibility is incomplete.')
        return
    row.all_active_tagged_qty = tagged_qty = flt(comparison.qty)
    row.untagged_erp_qty = max(erp_qty - tagged_qty, 0)
    row.tagged_excess_qty = max(tagged_qty - erp_qty, 0)


def _operation_wip_summary(data):
    if not any(row.get("certificate_posting_status")=="Operation WIP" for row in data):return []
    from cfg_kanban.services.hopper_inventory import report_summary
    return report_summary(data)


def _wip_columns():
    return [
        {"label":_("Operation Hopper"),"fieldname":"operation_hopper","fieldtype":"Link","options":"CFG Kanban Handling Unit","width":150},
        {"label":_("Work Order"),"fieldname":"work_order","fieldtype":"Link","options":"Work Order","width":150},
        {"label":_("Original Work Order"),"fieldname":"original_work_order","fieldtype":"Link","options":"Work Order","width":150},
        {"label":_("Carry In"),"fieldname":"carry_in","fieldtype":"Link","options":"CFG Kanban Hopper Carry In","width":120},
        {"label":_("WO Status"),"fieldname":"work_order_status","width":120},
        {"label":_("WIP Operation"),"fieldname":"source_operation","width":130},
        {"label":_("Operation WIP Qty"),"fieldname":"operation_wip_qty","fieldtype":"Float","width":145},
        {"label":_("WIP Reserved"),"fieldname":"operation_wip_reserved_qty","fieldtype":"Float","width":125},
        {"label":_("WIP Available"),"fieldname":"operation_wip_available_qty","fieldtype":"Float","width":125},
    ]
