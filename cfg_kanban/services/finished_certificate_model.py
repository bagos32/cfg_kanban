"""Typed finished-tag data snapshots. No stock posting or database side effects."""
from copy import deepcopy

from cfg_kanban.services.certificate_data_model import canonical, signature

CONTEXT = "Finished Stock Tag"
VERSION = 1


def seal(value):
    result = deepcopy(value)
    result.pop("snapshot_hash", None)
    result["snapshot_hash"] = signature(result)
    return result


def checked(value):
    if not isinstance(value, dict):
        raise ValueError("Finished certificate data must be a versioned field snapshot")
    result = deepcopy(value)
    digest = result.pop("snapshot_hash", None)
    if result.get("version") != VERSION or not digest or signature(result) != digest:
        raise ValueError("Finished certificate data snapshot is invalid; use controlled recovery")
    result["snapshot_hash"] = digest
    return result


def shared(fields):
    return {row["key"]: {key: row[key] for key in ("data_type", "target_field", "value")}
            for row in fields if row["value_scope"] == "Shared Value"}


def require_compatible(previous, incoming):
    if shared(previous) != shared(incoming):
        raise ValueError("Inherited certificate fields differ from the existing tag; use a separate output tag")


def combine(previous, incoming, reference):
    """Append one posted increment; retries retain exactly the same evidence."""
    old = checked(previous) if previous else None
    fields = deepcopy(incoming)
    evidence = deepcopy(old.get("evidence", [])) if old else []
    existing = next((row for row in evidence if row["declaration"] == reference["declaration"]), None)
    if existing:
        if canonical(existing) != canonical(reference):
            raise ValueError("Finished output retry differs from its recorded evidence")
        return old
    if old:
        require_compatible(old["fields"], fields)
        by_key = {row["key"]: row for row in old["fields"]}
        for field in fields:
            if field["value_scope"] == "Per Report":
                reports = {canonical(row): row for row in by_key.get(field["key"], {}).get("reports", [])}
                reports.update({canonical(row): row for row in field.get("reports", [])})
                field["reports"] = [reports[key] for key in sorted(reports)]
        # Per-report fields are source report evidence, never synthetic FG serials.
        fields += [deepcopy(row) for row in old["fields"] if row["key"] not in {r["key"] for r in fields}]
    evidence.append(deepcopy(reference))
    return seal(dict(version=VERSION, fields=sorted(fields, key=lambda row: row["key"]),
                     evidence=sorted(evidence, key=lambda row: row["declaration"])))


def expiry(fields):
    dates = {row["value"] for row in fields if row.get("target_field") == "expiry_date"}
    if len(dates) > 1:
        raise ValueError("Certificate mappings disagree on finished tag expiry")
    return next(iter(dates)) if dates else None


def coalesce(fields):
    """Several packaging components may prove the same field, never overwrite it."""
    result = {}
    for original in fields:
        field = deepcopy(original)
        old = result.get(field['key'])
        if old:
            if (old['data_type'],old['value_scope']) != (field['data_type'],field['value_scope']):
                raise ValueError('Certificate mappings disagree on field type or scope')
            if field['value_scope'] == 'Shared Value':
                if canonical(old['value']) != canonical(field['value']):
                    raise ValueError('Consumed certificate values differ; use separate physical groups')
            else:
                old['reports'] += field.get('reports', [])
            old['source_proofs'] += field.get('source_proofs', [])
            if field['target_field'] == 'expiry_date':old['target_field'] = 'expiry_date'
        else:
            result[field['key']] = field
    return [result[key] for key in sorted(result)]
