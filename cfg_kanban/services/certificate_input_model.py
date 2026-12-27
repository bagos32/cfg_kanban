"""Quantity and identity contracts for shared Certificate Process inputs. No stock writes."""
import math

EPS = 0.000001


def positive(value, label="Quantity", zero=False):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(label + " must be a finite number")
    if not math.isfinite(number) or number < 0 or (not zero and number == 0):
        raise ValueError(label + " must be finite and " + ("non-negative" if zero else "positive"))
    return number


def normalise_sources(rows):
    if not isinstance(rows, list) or not rows or len(rows) > 50:
        raise ValueError("Select between one and fifty exact material sources")
    result, seen = [], set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid material source")
        code = str(row.get("scan_value") or "").strip()
        if not code or len(code) > 500 or code in seen:
            raise ValueError("Scan each exact source once and give its total quantity")
        seen.add(code)
        source = {"scan_value": code, "qty": positive(row.get("qty"))}
        if row.get("source_identity"):
            source["source_identity"] = str(row["source_identity"])
            if len(source["source_identity"]) > 128:raise ValueError("Invalid source identity snapshot")
        if row.get("barcode_verification"):
            if not isinstance(row["barcode_verification"], str) or len(row["barcode_verification"]) > 140:
                raise ValueError("Invalid printed Item Barcode verification reference")
            source["barcode_verification"] = row["barcode_verification"]
        result.append(source)
    return result


def plan_progress(inputs, previous, good, reject):
    """Apply confirmed source order; preserve every source in immutable micro-lot evidence."""
    good, reject = positive(good, "Good quantity"), positive(reject, "Reject quantity", zero=True)
    used = {}
    for allocation in previous:
        key = allocation["input"]
        used[key] = used.get(key, 0) + positive(allocation.get("good_qty", 0), zero=True) + positive(allocation.get("reject_qty", 0), zero=True)
    result = []
    for source in inputs:
        available = positive(source["qty"]) - used.get(source["name"], 0)
        if available < -EPS:
            raise ValueError("Recorded source usage exceeds its claim; reconcile before continuing")
        take_good = min(max(available, 0), good)
        take_reject = min(max(available - take_good, 0), reject)
        if take_good + take_reject > EPS:
            result.append({"input": source["name"], "good_qty": take_good, "reject_qty": take_reject})
            good -= take_good
            reject -= take_reject
    if good + reject > EPS:
        raise ValueError("Progress exceeds the selected material quantity")
    return result


def totals(rows):
    result = {}
    for row in rows:
        item = result.setdefault(row["input"], {"good_qty": 0, "reject_qty": 0})
        for field in ("good_qty", "reject_qty"):
            item[field] += positive(row.get(field, 0), zero=True)
    return result


def validate_binding(claim, declaration, entry, line, unit):
    if declaration.get("status") != "Posted" or entry.get("docstatus") != 1 or entry.get("purpose") != "Manufacture":
        raise ValueError("Exact source Manufacture has not been submitted")
    if entry.get("name") != declaration.get("stock_entry") or entry.get("work_order") != declaration.get("work_order"):
        raise ValueError("Source Manufacture does not belong to the original declaration")
    if line.get("status") != "Confirmed" or line.get("handling_unit") != unit.get("name") or line.get("name") != declaration.get("material_trace_line"):
        raise ValueError("Source trace/HUT binding changed; reconcile the original declaration")
    for key, actual in (("company", unit.get("inventory_company")), ("item_code", unit.get("item_code")),
                        ("stock_uom", unit.get("stock_uom")), ("source_warehouse", unit.get("current_warehouse")),
                        ("source_batch", unit.get("batch_no"))):
        if (claim.get(key) or "") != (actual or ""):
            raise ValueError("Source settlement does not match the original " + key)
    if unit.get("identity_state") != "Active" or unit.get("quality_state") != "Released":
        raise ValueError("Settled source stock is not Active and Released")
    if abs(float(line.get("qty") or 0) - float(declaration.get("qty") or 0)) > EPS:
        raise ValueError("Source quantity changed; reconcile provisional certification")
    if float(claim.get("qty") or 0) > float(declaration.get("qty") or 0) + EPS:
        raise ValueError("Claim exceeds accepted source output")
    if unit.get("origin_reference_name") != entry.get("name"):
        raise ValueError("Activated HUT does not originate from the exact source Manufacture")


def require_manifest(actual, expected):
    if len(actual) != len(expected):
        raise ValueError("Certificate Repack rows changed; recreate through controlled recovery")
    for row, approved in zip(actual, expected):
        for field, value in approved.items():
            other = row.get(field)
            if field in ("qty", "conversion_factor", "transfer_qty"):
                if abs(positive(other, field, zero=True) - float(value)) > EPS:
                    raise ValueError("Certificate Repack quantity changed")
            elif (other or "") != (value or ""):
                raise ValueError("Certificate Repack changed its approved " + field)
