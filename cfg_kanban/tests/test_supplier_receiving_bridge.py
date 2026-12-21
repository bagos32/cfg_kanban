"""Desktop supplier receipt bridge contracts using isolated native-shaped records."""

import contextlib
import contextvars
import json
import sys
import types
import unittest
from unittest.mock import Mock, patch

from cfg_kanban.services import permission_bridge_model as model
from cfg_kanban.tests.test_network_display import Row, load


class Doc(Row):
    def db_set(self, values):
        self.update(values)


class SupplierReceivingBridgeTests(unittest.TestCase):
    def setUp(self):
        self.profile = Row(name="PROFILE", employee="EMP")
        self.session = Row(name="SESSION", terminal_user="terminal", terminal_browser_hash="browser")
        self.cycle = Row(name="KCY", company="A", signal="SIGNAL", kanban_card="CARD",
                         purchase_order="PO", purchase_order_item="ROW", kanban_master="MASTER",
                         status="Ordered", modified="1")
        self.master = Row(name="MASTER", modified="1", destination_warehouse="STORE",
                          rejected_warehouse="REJECT", receipt_posting_mode="Submit After Receiver Confirmation")
        self.po = Row(name="PO", modified="1", supplier="SUPPLIER")
        self.row = Row(name="ROW", item_code="ITEM", uom="Box", stock_uom="Nos", conversion_factor=10)
        self.setup = Row(name="SETUP", execution_user="private")
        self.permission = Row(roles=["Purchase Manager"])
        self.commands = {}
        self.documents = {}
        self.session_user = Row(user="terminal")
        self.db = Row(get_value=self.get_value, commit=Mock(), rollback=Mock())
        self.enqueue = Mock()
        self.frappe = Row(session=self.session_user, local=Row(request=object()),
            PermissionError=PermissionError, get_doc=self.get_doc, db=self.db,
            enqueue=self.enqueue, throw=self.throw, parse_json=json.loads,
            as_json=json.dumps, set_user=lambda user: self.session_user.update(user=user),
            get_traceback=lambda: "private diagnostic", permissions=Row(has_permission=Mock(return_value=False)))
        self.receiving = Row(_number=float, _check=Mock(), protect_receipt_scope=Mock())
        self.purchase = Row(assert_no_draft_receipt=Mock(), purchase_receipt_payload=self.payload)
        self.audit = Mock()
        self.ns = load("services/supplier_receiving_bridge.py", dict(
            frappe=self.frappe, receiving=self.receiving, model=model, purchase=self.purchase,
            ContextVar=contextvars.ContextVar, contextmanager=contextlib.contextmanager,
            cint=int, now_datetime=lambda: "now", record=self.audit,
            canonical_key=lambda *parts: ":".join(parts), insert_once=self.insert_once))
        self.actor = dict(profile=self.profile, session=self.session, cycle=self.cycle,
            master=self.master, po=self.po, row=self.row, setup=self.setup, permission=self.permission,
            context={"outstanding_qty": 2}, basis="basis")
        self.ns["_authorize"] = Mock(return_value=self.actor)
        self.gateway = types.ModuleType("cfg_kanban.integrations.erp_gateway")
        self.gateway.execute_command = Mock(side_effect=self.post)
        self.module_patch = patch.dict(sys.modules, {self.gateway.__name__: self.gateway})
        self.module_patch.start()
        self.addCleanup(self.module_patch.stop)

    @staticmethod
    def throw(message, error=ValueError):
        raise error(message)

    def get_doc(self, doctype, name=None, **kwargs):
        if isinstance(doctype, dict):
            return Doc(doctype)
        records = {
            "CFG Kanban Cycle": {"KCY": self.cycle},
            "CFG Kanban Operator Profile": {"PROFILE": self.profile},
            "CFG Kanban Operator Session": {"SESSION": self.session},
            "CFG ERP Command": self.commands,
            "Purchase Receipt": self.documents,
            "Purchase Order": {"PO": self.po},
            "CFG Kanban Master": {"MASTER": self.master},
        }
        return records[doctype][name]

    def get_value(self, doctype, filters, field, **kwargs):
        if doctype == "CFG Kanban Permission Bridge":
            return "SETUP"
        for doc in self.commands.values():
            if all(doc.get(k) in v[1] if isinstance(v, list) else doc.get(k) == v
                   for k, v in filters.items()):
                return doc.get(field)
        return None

    def insert_once(self, doc, key, **kwargs):
        self.assertTrue(kwargs["ignore_permissions"])
        doc.update(name="CMD-" + str(len(self.commands) + 1), idempotency_key=key)
        self.commands[doc.name] = doc
        return doc, True

    def payload(self, cycle, master, context, delivered_qty, accepted_qty, rejected_qty,
                supplier_delivery_note=None, *, block_on_mismatch=True):
        self.assertFalse(block_on_mismatch)
        return dict(purchase_order=cycle.purchase_order, purchase_order_item=cycle.purchase_order_item,
            delivered_qty=delivered_qty, accepted_qty=accepted_qty, rejected_qty=rejected_qty,
            warehouse=master.destination_warehouse, rejected_warehouse=master.rejected_warehouse,
            supplier_delivery_note=supplier_delivery_note, submit=True)

    def queue(self, token="original-request-12345", basis="basis", delivered=2):
        return self.ns["queue"]("KCY", self.profile, self.session, delivered, 1, 1,
                                "DO-001", token, basis)

    def post(self, command_name):
        self.assertEqual(self.session_user.user, "private")
        command = self.commands[command_name]
        payload = json.loads(command.request_payload)
        self.ns["assert_command"](command, payload)
        doc = Doc(doctype="Purchase Receipt", name="PR-1", docstatus=1, company="A",
                  cfg_kanban_cycle="KCY", cfg_kanban_signal="SIGNAL", supplier="SUPPLIER",
                  supplier_delivery_note="DO-001")
        self.documents[doc.name] = doc
        command.update(status="Completed", target_document=doc.name)
        return doc

    def test_native_read_create_submit_grant_retains_native_path(self):
        self.frappe.permissions.has_permission.return_value = True
        self.assertFalse(self.ns["select"]("KCY", self.profile, self.session))
        self.frappe.permissions.has_permission.return_value = False
        self.assertTrue(self.ns["select"]("KCY", self.profile, self.session))
        self.frappe.permissions.has_permission.side_effect = lambda doctype, *a, **kw: doctype != "CFG ERP Command"
        self.assertTrue(self.ns["select"]("KCY", self.profile, self.session))

    def test_queue_retry_is_one_command_and_one_worker(self):
        first = self.queue()
        second = self.queue()
        self.assertEqual(first, second)
        self.enqueue.assert_called_once()
        command = self.commands[first["job_name"]]
        self.assertEqual(command.requested_by_operator, "EMP")
        self.assertEqual(command.operator_session, "SESSION")
        with self.assertRaisesRegex(PermissionError, "different inputs"):
            self.queue(delivered=3)
        with self.assertRaisesRegex(ValueError, "already has a pending"):
            self.queue(token="another-request-67890")
        self.assertEqual(len(self.commands), 1)

    def test_queue_rejects_stale_pos_before_creating_a_command(self):
        with self.assertRaisesRegex(ValueError, "changed"):
            self.queue(basis="old")
        self.assertFalse(self.commands)
        self.enqueue.assert_not_called()

    def test_private_worker_posts_once_and_returns_only_receipt_identity(self):
        name = self.queue()["job_name"]
        self.frappe.local.request = None
        for _ in range(2):
            self.ns["execute"](name)
        self.gateway.execute_command.assert_called_once_with(name)
        self.assertEqual(self.session_user.user, "terminal")
        self.audit.assert_called_once()
        self.assertEqual(self.audit.call_args.kwargs["operator"], "EMP")
        result = self.queue()
        self.assertEqual(result["state"], "Completed")
        self.assertEqual(result["value"]["purchase_receipt"], "PR-1")
        self.assertEqual(result["value"]["rejected_qty"], 1)
        self.assertNotIn("request_payload", result)

    def test_command_cannot_post_from_http_or_after_permission_revocation(self):
        name = self.queue()["job_name"]
        command = self.commands[name]
        with self.assertRaises(PermissionError):
            self.ns["assert_command"](command, json.loads(command.request_payload))
        self.frappe.local.request = None
        self.ns["_authorize"].side_effect = PermissionError("Mirror revoked")
        self.ns["execute"](name)
        self.gateway.execute_command.assert_not_called()
        self.assertEqual(command.status, "Failed")
        self.assertEqual(command.last_error, "private diagnostic")

    def test_pending_worker_does_not_use_changed_receipt_basis(self):
        name = self.queue()["job_name"]
        self.actor["basis"] = "changed"
        self.frappe.local.request = None
        self.ns["execute"](name)
        self.gateway.execute_command.assert_not_called()
        self.assertEqual(self.commands[name].status, "Failed")
