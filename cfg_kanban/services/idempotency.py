import hashlib
import json

import frappe


def canonical_key(namespace: str, *parts) -> str:
    raw = json.dumps([namespace, *parts], separators=(",", ":"), sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def get_existing(doctype: str, key: str):
    name = frappe.db.get_value(doctype, {"idempotency_key": key}, "name")
    return frappe.get_doc(doctype, name) if name else None


def insert_once(doc, key: str, *, ignore_permissions=False):
    """Database unique fields are the final guard when concurrent workers race."""
    from cfg_kanban.services.permission_bridge_model import SUPERVISOR_ACTOR
    internal = False
    if SUPERVISOR_ACTOR.get() is not None:
        from cfg_kanban.services.supervisor_bridge import internal_command
        internal = internal_command(doc)
    existing = get_existing(doc.doctype, key)
    if existing:
        if internal:
            internal_command(existing)
        return existing, False
    # A controlled system Command is not a browser CRUD grant. Its exact Signal
    # intent has already been checked; ERP target writes keep their own checks.
    ignore_permissions = ignore_permissions or internal
    doc.idempotency_key = key
    try:
        doc.insert(ignore_permissions=ignore_permissions)
        return doc, True
    except frappe.UniqueValidationError:
        return get_existing(doc.doctype, key), False
