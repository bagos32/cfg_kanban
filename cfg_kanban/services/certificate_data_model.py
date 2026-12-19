"""Versioned certificate data contract. No database or scanner side effects."""
import hashlib
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

MAX_FIELDS = 24
MAX_PAYLOAD = 4096
MAX_VALUE = 140
TYPES = {"Date", "Data", "Integer", "Float"}
LEGACY = ("printed_expiry", "first_output_serial", "last_output_serial")
DATE_FORMATS = {"ISO": "%Y-%m-%d", "YYYYMMDD": "%Y%m%d", "DDMMYYYY": "%d%m%Y"}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def signature(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def definitions(rows):
    result, keys, identifiers = [], set(), set()
    if len(rows) > MAX_FIELDS:
        raise ValueError(f"At most {MAX_FIELDS} certificate data fields are supported")
    for row in rows:
        key = str(row.get("field_key") or "").strip()
        identifier = str(row.get("scan_identifier") or "").strip()
        kind = row.get("data_type")
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,47}", key):
            raise ValueError("Certificate field keys must be lower-case identifiers (up to 48 characters)")
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,31}", identifier):
            raise ValueError(f"{key}: Scan Identifier must be an uppercase identifier")
        if key in keys or identifier in identifiers:
            raise ValueError(f"Duplicate certificate field key or scan identifier: {key} / {identifier}")
        if kind not in TYPES:
            raise ValueError(f"{key}: unsupported data type")
        if row.get("capture_stage") not in (None, "", "Output Report"):
            raise ValueError(f"{key}: only Output Report capture is supported")
        if not str(row.get("label") or "").strip():
            raise ValueError(f"{key}: Label is required")
        if key == "printed_expiry" and kind != "Date":
            raise ValueError("printed_expiry must be Date")
        if key in LEGACY[1:] and kind != "Data":
            raise ValueError("Printed serial boundaries must remain Data to preserve leading zeros")
        scope = row.get("value_scope") or "Shared Value"
        if scope not in ("Shared Value", "Per Report"):
            raise ValueError(f"{key}: unsupported value scope")
        scope = "Per Report" if key in LEGACY[1:] else scope
        if key == "printed_expiry" and scope != "Shared Value":
            raise ValueError("Printed expiry must be a Shared Value for its output tag")
        maximum = int(row.get("max_length") or MAX_VALUE)
        precision = int(row.get("decimal_places") or 0)
        if not 1 <= maximum <= MAX_VALUE or not 0 <= precision <= 6:
            raise ValueError(f"{key}: invalid length or decimal precision")
        fmt = row.get("input_format") or "ISO"
        if kind == "Date" and fmt not in DATE_FORMATS:
            raise ValueError(f"{key}: choose ISO, YYYYMMDD or DDMMYYYY")
        lower, upper = row.get("minimum_value"), row.get("maximum_value")
        lower = str(lower).strip() if lower not in (None, "") else None
        upper = str(upper).strip() if upper not in (None, "") else None
        if kind in ("Integer", "Float"):
            try:
                if any(not Decimal(v).is_finite() for v in (lower, upper) if v is not None):
                    raise InvalidOperation
                if lower is not None and upper is not None and Decimal(lower) > Decimal(upper):
                    raise InvalidOperation
            except InvalidOperation:
                raise ValueError(f"{key}: invalid numeric limits") from None
        item = dict(field_key=key, label=str(row["label"]).strip()[:100], data_type=kind,
                    capture_stage="Output Report",
                    required=bool(int(row.get("required") or 0)), scan_identifier=identifier,
                    input_format=fmt, max_length=maximum, decimal_places=precision,
                    minimum_value=lower, maximum_value=upper,
                    value_scope=scope,
                    default_value=str(row.get("default_value") or "").strip(),
                    certificate_type=row.get("certificate_type"), revision=row.get("revision"))
        if item["default_value"]:
            item["default_value"] = typed_value(item, item["default_value"])
        keys.add(key); identifiers.add(identifier); result.append(item)
    return result


def typed_value(field, raw):
    kind = field["data_type"]
    if raw is None or raw == "":
        return None
    if isinstance(raw, (dict, list, bool)):
        raise ValueError(f"{field['label']}: enter one {kind} value")
    value = str(raw).strip()
    if not value or len(value) > field.get("max_length", MAX_VALUE):
        raise ValueError(f"{field['label']}: value is blank or too long")
    if any(ord(c) < 32 or ord(c) == 127 for c in value) or "CMD:" in value or "&&" in value:
        raise ValueError(f"{field['label']}: reserved markers or control characters are not allowed")
    if kind == "Data":
        return value
    if kind == "Date":
        try:
            # ISO is also the canonical touch/control value for non-ISO scan formats.
            fmt = "%Y-%m-%d" if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) else DATE_FORMATS[field.get("input_format", "ISO")]
            parsed = datetime.strptime(value, fmt).date()
            if parsed.strftime(fmt) != value:
                raise ValueError
            return parsed.isoformat()
        except (ValueError, KeyError):
            raise ValueError(f"{field['label']}: invalid date or configured format") from None
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", value):
        raise ValueError(f"{field['label']}: enter a finite number without exponent notation")
    number = Decimal(value)
    if not number.is_finite() or abs(number) > Decimal("1000000000000"):
        raise ValueError(f"{field['label']}: number is out of range")
    places = 0 if kind == "Integer" else field.get("decimal_places", 0)
    if number.as_tuple().exponent < -places and number != number.quantize(Decimal(1).scaleb(-places)):
        raise ValueError(f"{field['label']}: at most {places} decimal places are allowed")
    for bound, op in (("minimum_value", lambda n, b: n < b), ("maximum_value", lambda n, b: n > b)):
        if field.get(bound) is not None and op(number, Decimal(field[bound])):
            raise ValueError(f"{field['label']}: number is outside its configured limits")
    return int(number) if kind == "Integer" else float(number)


def validate(schema, values, *, partial=False, defaults=False):
    if not isinstance(values, dict):
        raise ValueError("Certificate data must be a field/value object")
    fields = {f["field_key"]: f for f in schema.get("fields", [])}
    unknown = set(values) - fields.keys()
    if unknown:
        raise ValueError("Unavailable certificate fields: " + ", ".join(sorted(unknown)))
    result = {}
    for key, field in fields.items():
        raw = values.get(key)
        if defaults and raw in (None, ""):
            raw = field.get("default_value")
        value = typed_value(field, raw)
        if value is None:
            if field["required"] and not partial:
                raise ValueError(field["label"] + " is required")
            continue
        result[key] = value
    return result


def parse_scan(schema, payload, staged=None):
    if not isinstance(payload, str) or len(payload) > MAX_PAYLOAD:
        raise ValueError("Certificate QR exceeds the maximum payload length")
    payload = payload.strip()
    if not payload.startswith("CMD:"):
        raise ValueError("Certificate data must start with CMD:")
    if payload.endswith("&&"):
        raise ValueError("Trailing certificate QR delimiter")
    available = {f["scan_identifier"]: f["field_key"] for f in schema.get("fields", [])}
    values = {}
    cursor = 0
    while cursor < len(payload):
        header = re.match(r"CMD:([A-Z][A-Z0-9_]{0,31}):", payload[cursor:])
        if not header:
            raise ValueError("Malformed certificate QR segment or delimiter")
        start = cursor + header.end()
        following = payload.find("CMD:", start)
        end = following if following >= 0 else len(payload)
        raw = payload[start:end]
        if following >= 0 and raw.endswith("&&"):
            raw = raw[:-2]
        if not raw or "&&" in raw:
            raise ValueError("Malformed certificate QR segment or delimiter")
        identifier = header.group(1)
        if identifier not in available:
            raise ValueError("Unavailable certificate scan identifier: " + identifier)
        key = available[identifier]
        if key in values:
            raise ValueError("Duplicate certificate field in QR: " + identifier)
        values[key] = raw
        cursor = end
    # No mutation until every segment and the pre-existing staged values are valid.
    return validate(schema, {**(staged or {}), **values}, partial=True)


def shared_values(schema, values):
    return {f["field_key"]: values.get(f["field_key"]) for f in schema.get("fields", [])
            if f.get("value_scope") != "Per Report"}


def require_compatible(schema, existing, proposed):
    if shared_values(schema, existing) != shared_values(schema, proposed):
        raise ValueError("Certificate data differs from the existing output tag/group; use a separate compatible output tag")


def encode_scan(schema, values, delimiter=False):
    normalized = validate(schema, values, partial=True)
    parts = []
    for field in schema.get("fields", []):
        key = field["field_key"]
        if key in normalized:
            value = normalized[key]
            if field["data_type"] == "Date":
                value = date.fromisoformat(value).strftime(DATE_FORMATS[field.get("input_format", "ISO")])
            parts.append(f"CMD:{field['scan_identifier']}:{value}")
    if not parts:
        raise ValueError("Select at least one certificate data value")
    payload = ("&&" if delimiter else "").join(parts)
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("Certificate QR exceeds the maximum payload length")
    return payload
