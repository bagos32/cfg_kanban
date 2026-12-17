"""Per-physical-Card initial activation policy; independent gates stay authoritative."""
import json

import frappe

from cfg_kanban.services.automation_policy import get_automation_policy_snapshot, AUTOMATION_LEVELS

INHERIT = 'Inherit Master / Settings'
REQUIRE = 'Require Supervisor Approval'
AUTOMATIC = 'Automatic Activation'
POLICIES = (INHERIT, REQUIRE, AUTOMATIC)
PHYSICAL_TYPES = ('Physical Unit Card', 'Physical Batch Card')
CONFIGURATION_ROLES = ('CFG Kanban System Maintenance', 'System Manager',
                       'Manufacturing Manager', 'Purchase Manager', 'Stock Manager')


def card_policy(card):
    return card.get('signal_approval_policy') or INHERIT


def validate_card_policy(card):
    policy = card_policy(card)
    if policy not in POLICIES:
        frappe.throw('Select a valid Initial Signal Approval policy')
    card.signal_approval_policy = policy
    if policy != INHERIT and card.card_type not in PHYSICAL_TYPES:
        frappe.throw('Initial Signal Approval overrides apply only to physical Unit or Batch Cards')
    before = None if card.is_new() else card.get_doc_before_save()
    previous = card_policy(before) if before else INHERIT
    if policy == previous:
        return
    if before and before.get('active_cycle'):
        frappe.throw('Complete or cancel the active Cycle before changing this Card initial approval policy')
    if frappe.session.user != 'Administrator' and not set(frappe.get_roles()).intersection(CONFIGURATION_ROLES):
        frappe.throw('Only a Kanban setup manager may change Initial Signal Approval', frappe.PermissionError)


def get_card_automation_policy_snapshot(master, card, cycle=None):
    master_policy = get_automation_policy_snapshot(master)
    selected = card_policy(card)
    result = dict(master_policy, master_source=master_policy['source'],
        master_configured_level=master_policy['configured_level'], master_effective_level=master_policy['effective_level'],
        card_policy=selected, card=card.name, card_revision=card.get('revision'), scope='Initial Physical Card Signal')
    if card.card_type not in PHYSICAL_TYPES:
        return result
    if card.kanban_master != master.name:
        frappe.throw('Card and activation-policy Master do not match')
    if selected == AUTOMATIC:
        result.update(source='Card Override', configured_level='Automatic', effective_level='Automatic')
    elif selected == REQUIRE:
        result.update(source='Card Override', configured_level='Approval', effective_level='Approval')
    elif selected != INHERIT:
        # Old/malformed data must never inherit a weaker Automatic default.
        result.update(source='Invalid Card Policy', configured_level='Approval', effective_level='Approval')
    if cycle and cycle.get('signal'):
        # Controlled QR replacement changes the Cycle's Card link, but the
        # original Signal and its activation decision remain historical facts.
        saved = frappe.db.get_value('CFG Kanban Signal',
            {'name': cycle.signal, 'kanban_cycle': cycle.name, 'kanban_master': master.name},
            ['automation_level', 'activation_policy_snapshot', 'kanban_card'], as_dict=True)
        if saved:
            try:
                snapshot = json.loads(saved.activation_policy_snapshot or '{}')
            except (TypeError, ValueError):
                snapshot = {}
            if (isinstance(snapshot, dict) and snapshot.get('card') == saved.kanban_card
                    and snapshot.get('effective_level') == saved.automation_level
                    and saved.automation_level in AUTOMATION_LEVELS):
                return snapshot
            # Legacy Signals have an effective-level snapshot but no source JSON.
            result.update(source='Saved Signal', effective_level=(saved.automation_level
                if saved.automation_level in AUTOMATION_LEVELS else 'Approval'))
    return result
