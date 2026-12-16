"""Ordered, read-only Desk playback over existing Dashboard providers."""
import hashlib
import json

import frappe
from frappe.model import get_permitted_fields
from cfg_kanban.services import dashboard_lists as lists
from cfg_kanban.services.display_read_access import readable_rows

VIEW = 'Profile Sequence'
PROFILE = 'CFG Kanban Dashboard Profile'
ENTRY = 'CFG Kanban Dashboard Sequence Entry'
MAX_ENTRIES = 20
SOURCE_FIELDS = ['name', 'profile_name', 'active', 'view_type', 'modified']


def _deny():
    frappe.throw('Profile Sequence cannot read every selected Dashboard Profile. '
                 'Review its active profiles and native Read scope.', frappe.PermissionError)


def configuration(profile):
    if profile.view_type != VIEW or profile.access_mode != 'Read Only':
        frappe.throw('Profile Sequence requires Read Only access')
    entries = []
    for row in profile.get('sequence_entries') or []:
        name = row.get('dashboard_profile')
        if not isinstance(name, str) or not name.strip() or name == profile.name:
            frappe.throw('Select another Dashboard Profile in each sequence row')
        entries.append(dict(profile=name, page_seconds=lists.integer(
            row.get('page_seconds'), 15, 5, 300, 'Sequence seconds per page')))
    if not 1 <= len(entries) <= MAX_ENTRIES:
        frappe.throw('Select between 1 and 20 Profiles to Cycle')
    return entries


def _fields(doctype, fields, user, parent=None):
    allowed = set(get_permitted_fields(doctype, user=user, parenttype=parent,
        permission_type='read', ignore_virtual=True))
    if not set(fields).issubset(allowed):
        _deny()


def _sources(profile, user, entries, *, display=False):
    if not user or user == 'Guest' or (not display and user != frappe.session.user):
        _deny()
    _fields(PROFILE, ['name', 'profile_name'], user)
    # Table containers are not database fields in Frappe's field catalogue.
    meta = frappe.get_meta(PROFILE)
    field = meta.get_field('sequence_entries')
    if not field or field.fieldtype != 'Table' or field.options != ENTRY:
        _deny()
    if int(field.permlevel or 0) and int(field.permlevel) not in meta.get_permlevel_access(permission_type='read', user=user):
        _deny()
    _fields(ENTRY, ['dashboard_profile', 'page_seconds'], user, PROFILE)
    _fields(PROFILE, SOURCE_FIELDS, user)
    names = {e['profile'] for e in entries}
    rows = readable_rows(PROFILE, user=user, fields=SOURCE_FIELDS,
        filters={'name': ['in', sorted(names)]}, limit_page_length=MAX_ENTRIES+1)
    if names != {r.name for r in rows}:
        _deny()
    if any(not r.active or r.view_type == VIEW for r in rows):
        frappe.throw('Profiles to Cycle must be active individual Dashboard Profiles; nested sequences are not supported')
    return {r.name:r for r in rows}


def validate_configuration(profile):
    entries = configuration(profile)
    _sources(profile, frappe.session.user, entries)
    return entries


def _selection(profile, user, position, version, *, display=False):
    if not profile.active:
        _deny()
    entries = configuration(profile)
    sources = _sources(profile, user, entries, display=display)
    revision = hashlib.sha256(json.dumps([profile.name, profile.get('modified'), entries,
        [dict(sources[name]) for name in sorted(sources)]], sort_keys=True, default=str).encode()).hexdigest()
    index = lists.integer(position, 0, 0, MAX_ENTRIES-1, 'Sequence position')
    if index >= len(entries) or (version and version != revision):
        index = 0
    selected = entries[index]
    return dict(name=profile.name, title=profile.profile_name, version=revision, index=index,
        current_profile=selected['profile'], page_seconds=selected['page_seconds'],
        entries=[dict(entry, title=sources[entry['profile']].profile_name) for entry in entries])


def _display_selection(profile, user, position=0, version=None):
    return _selection(profile, user, position, version, display=True)


def snapshot(profile, user, position, version, reader):
    selection = _selection(profile, user, position, version)
    # The API reader checks this exact source document and invokes its ordinary
    # provider. No other source's operational data is prefetched or cached here.
    data = reader(selection['current_profile'])
    if data.get('mode') == 'profile_sequence':
        frappe.throw('Nested Profile Sequences are not supported')
    data = dict(data)
    data['profile'] = dict(data['profile'], access_mode='Read Only', can_control_dispatch=False)
    return dict(mode='profile_sequence', dashboard=data, sequence=selection)
