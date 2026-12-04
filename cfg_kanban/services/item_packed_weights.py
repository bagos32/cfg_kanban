"""Optional Item packed-weight presets, copied once onto new office assignments."""
from decimal import Decimal

from cfg_kanban.services.route_planner_model import number


ITEM_FIELD = 'cfg_default_packed_grams_per_stock_uom'
ROW_FIELD = 'planner_grams_per_stock_uom'
INITIALIZED = 'planner_packed_weight_initialized'


def packed_grams(value):
    """None means unset; an explicitly configured zero is invalid."""
    if value is None or isinstance(value, str) and not value.strip():
        return None
    grams = number(value.strip() if isinstance(value, str) else value,
                   'Default Packed Grams per Stock UOM')
    if grams != grams.quantize(Decimal('0.000001')):
        raise ValueError('Default Packed Grams per Stock UOM supports at most six decimal places')
    return grams


def validate_item(doc, method=None):
    import frappe
    try:
        grams = packed_grams(doc.get(ITEM_FIELD))
    except ValueError as exc:
        frappe.throw(str(exc))
    # Optional Frappe Float fields serialize blanks as zero. Store the preset as
    # validated decimal text to distinguish "unset" from an invalid explicit 0.
    doc.set(ITEM_FIELD, format(grams, 'f') if grams is not None else None)


def item_preset(item, stock_uom):
    if not item.get('is_stock_item') or item.get('stock_uom') != stock_uom:
        return None
    grams = packed_grams(item.get(ITEM_FIELD))
    return float(grams) if grams is not None else None


def editable_draft(doc):
    return (doc.get('state') == 'Draft' and not doc.get('dispatch_plans')
            and not doc.get('open_route_plan') and not doc.get('dispatch_generated_on')
            and doc.get('driver_route_state') in (None, '', 'Not Started'))


def apply_to_new_assignment(doc, row, item, previous_keys, before=None):
    """Never refresh old weights or fill a deliberately cleared client default."""
    identity = (row.get('sales_order'), row.get('sales_order_item'))
    if (identity in previous_keys or row.get(INITIALIZED) in (True, 1, '1') or not editable_draft(doc)
            or before is not None and not editable_draft(before)):
        return
    if row.get(ROW_FIELD) in (None, '', 0, 0.0):
        row.set(ROW_FIELD, item_preset(item, row.get('stock_uom')))
    row.set(INITIALIZED, 1)
