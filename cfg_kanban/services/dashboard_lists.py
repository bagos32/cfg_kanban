"""Shared configuration and cache primitives for approved read-only Dashboard lists."""
import frappe


def integer(value, default, low, high, label):
    try:
        result = int(default if value in (None, '') else value)
        if float(value if value not in (None, '') else default) != result:
            raise ValueError()
    except (TypeError, ValueError, OverflowError):
        frappe.throw(label + ' must be a whole number')
    if not low <= result <= high:
        frappe.throw(f'{label} must be between {low} and {high}')
    return result


def columns(rows, catalog, defaults, label, maximum=15):
    rows = rows or [dict(column=catalog[key][0], width_weight=weight, enabled=1) for key, weight in defaults]
    enabled, seen = [], set()
    for row in rows:
        value = row.get('column')
        if not isinstance(value, str):
            frappe.throw('Choose a supported '+label+' column')
        key = value if value in catalog else next((k for k, v in catalog.items() if v[0] == value), None)
        if key not in catalog or key in seen:
            frappe.throw('Choose unique supported '+label+' columns')
        seen.add(key)
        weight = integer(row.get('width_weight'), 10, 1, 100, 'Column width weight')
        align, style = row.get('alignment') or 'Auto', row.get('display_format') or 'Auto'
        if align not in ('Auto', 'Left', 'Center', 'Right') or style not in ('Auto', 'Text', 'Date Only', 'Date and Time', 'Whole Number', 'One Decimal'):
            frappe.throw('Choose a supported column alignment and format')
        kind = catalog[key][1]
        if style in ('Date Only', 'Date and Time') and kind not in ('date', 'datetime'):
            frappe.throw('Date formatting requires a date column')
        if style in ('Whole Number', 'One Decimal') and kind not in ('number', 'quantity', 'percent', 'minutes'):
            frappe.throw('Number formatting requires a numeric column')
        if row.get('enabled'):
            enabled.append(dict(key=key, label=catalog[key][0], kind=kind, weight=weight,
                alignment=align.lower(), display_format=style))
    if not 1 <= len(enabled) <= maximum:
        frappe.throw(f'Enable between 1 and {maximum} '+label+' columns')
    return enabled


def cached(key, build, ttl=30):
    """One bounded build per site-scoped key; callers revalidate authority on every hit."""
    result = frappe.cache.get_value(key, expires=True)
    if result is None:
        with frappe.cache.lock(frappe.cache.make_key(key+':build'), timeout=15, blocking_timeout=2):
            result = frappe.cache.get_value(key, expires=True)
            if result is None:
                result = build()
                frappe.cache.set_value(key, result, expires_in_sec=ttl)
    return result
