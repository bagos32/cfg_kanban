"""Deterministic, stock-UOM source identities for back-to-back orders."""
import json
import math
from decimal import Decimal, InvalidOperation

EXACT = 'Sales Order Exact Quantity'
MODE = 'Order to Make'
REQUEST = 'CFG Kanban B2B Order'
POLICY = 'CFG Kanban Intercompany Order Policy'
TERMINAL = ('Cancelled', 'Needs Reconciliation')


def number(value):
    try:
        value = Decimal(str(value or 0))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError('Order quantity must be a finite number')
    if not value.is_finite():
        raise ValueError('Order quantity must be a finite number')
    return value


def canonical_number(value):
    return format(number(value).normalize(), "f")


def stock_quantity(row, *, outstanding=False):
    factor = number(row.get('conversion_factor'))
    if factor <= 0:
        raise ValueError('Sales Order line requires a positive Stock UOM conversion factor')
    qty = number(row.get('qty'))
    if outstanding:
        qty -= number(row.get('delivered_qty'))
    result = max(Decimal(0), qty) * factor
    if row.get('stock_qty') is not None and not outstanding:
        if abs(number(row.get('stock_qty')) - result) > Decimal('0.000001'):
            raise ValueError('Sales Order transaction and stock quantities disagree')
    converted = float(result)
    if not math.isfinite(converted):
        raise ValueError("Order stock quantity exceeds the supported numeric range")
    return converted


def source_snapshot(doc, rows):
    return dict(name=doc.name, company=doc.company, customer=doc.customer,
        amended_from=doc.get('amended_from'), policy=doc.get('cfg_b2b_policy'),
        items=[dict(name=r.name, item_code=r.item_code, qty=canonical_number(r.qty),
            uom=r.uom, stock_uom=r.stock_uom, conversion_factor=canonical_number(r.conversion_factor),
            stock_qty=stock_quantity(r), warehouse=r.get('warehouse'),
            delivery_date=str(r.get('delivery_date') or doc.get('delivery_date') or ''),
            mode=r.get('cfg_fulfilment_mode')) for r in rows])


def packed(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), default=str)
