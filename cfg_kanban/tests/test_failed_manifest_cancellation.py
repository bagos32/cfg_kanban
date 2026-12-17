"""Exercise cancellation of a failed dispatch without a live ERP site."""

import ast
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock


class Row(dict):
    __getattr__ = dict.get
    __setattr__ = dict.__setitem__

    def db_set(self, field, value=None, **kwargs):
        self.update(field if isinstance(field, dict) else {field: value})


class TestFailedManifestCancellation(unittest.TestCase):
    def setUp(self):
        self.manifest = Row(
            name="MANIFEST", doctype="CFG Kanban Movement Manifest", state="Exception",
            manifest_type="Internal Warehouse Transfer", dispatch_command="COMMAND",
            prepared_on="2026-12-01 10:00:00", logistics_route="ROUTE",
            source_company="COMPANY", source_warehouse="SOURCE",
            lines=[Row(name="LINE", handling_unit="TAG", visible_code="LABEL",
                       line_kind="Tagged Stock", dispatch_qty=10, stock_uom="Nos")],
        )
        self.command = Row(status="Failed", command_type="Create Internal Transfer Dispatch",
                           movement_manifest="MANIFEST")
        self.profile = Row(employee="SUPERVISOR", kanban_role="Supervisor", can_override=1)
        self.db = Mock()
        self.db.exists.return_value = False
        self.db.get_value.side_effect = lambda doctype, *args, **kwargs: (
            self.command if doctype == "CFG ERP Command" else 10
        )
        documents = {"MANIFEST": self.manifest, "ROUTE": Row(dispatch_responsibility="Dispatch")}
        self.get_doc = Mock(side_effect=lambda doctype, name, **kwargs: documents[name])
        self.ledger = Mock()
        self.events = Mock()
        namespace = {
            "frappe": SimpleNamespace(db=self.db, get_doc=self.get_doc, throw=self.throw,
                                       PermissionError=PermissionError,
                                       session=SimpleNamespace(user="supervisor@example.com")),
            "require_operator": lambda token, action: (self.profile, Row(name="SESSION")),
            "get_manifest": lambda name, token: self.manifest,
            "_require_route_responsibility": Mock(),
            "post_quantity_event": self.ledger,
            "now_datetime": lambda: "2026-12-01 11:00:00",
            "canonical_key": lambda *parts: ":".join(parts),
            "flt": lambda value: float(value or 0),
            "record": self.events,
        }
        source = Path(__file__).resolve().parents[1] / "api" / "logistics.py"
        names = {"cancel_manifest", "_unposted_failed_dispatch", "_cancel_standalone_manifest",
                 "_assert_failed_dispatch_reservation", "_resolve_failed_dispatch_exceptions"}
        functions = [node for node in ast.parse(source.read_text()).body
                     if isinstance(node, ast.FunctionDef) and node.name in names]
        for function in functions:
            function.decorator_list = []
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), "exec"), namespace)
        self.cancel = namespace["cancel_manifest"]

    @staticmethod
    def throw(message, exc=ValueError):
        raise exc(message)

    def test_supervisor_cancels_once_through_the_quantity_ledger(self):
        for _ in range(2):
            self.cancel("MANIFEST", " Verified physical count ", "TOKEN")
        self.assertEqual(self.manifest.state, "Cancelled")
        self.assertEqual(self.manifest.cancelled_by, "SUPERVISOR")
        self.assertEqual(self.manifest.cancellation_reason, "Verified physical count")
        self.assertEqual(self.command.status, "Failed")
        self.ledger.assert_called_once()
        movement = self.ledger.call_args.kwargs
        self.assertEqual(
            (movement["event_type"], movement["source_handling_unit"], movement["qty"]),
            ("Unreserve", "TAG", 10),
        )
        self.events.assert_called_once()
        self.get_doc.assert_any_call("CFG Kanban Movement Manifest", "MANIFEST", for_update=True)
        self.assertTrue(self.db.get_value.call_args_list[0].kwargs["for_update"])
        exception_filter = self.db.set_value.call_args.args[1]
        self.assertEqual(exception_filter["reference_name"], "COMMAND")

    def test_in_flight_completed_and_posted_transfers_are_rejected(self):
        for status in ("Pending", "Running", "Completed", "Failed"):
            with self.subTest(status=status):
                self.command.status = status
                self.db.exists.return_value = status == "Failed"
                with self.assertRaisesRegex(ValueError, "no ERP document"):
                    self.cancel("MANIFEST", "Count corrected", "TOKEN")
        self.ledger.assert_not_called()
        self.db.set_value.assert_not_called()

    def test_mismatched_reservation_cannot_release_other_stock(self):
        self.db.get_value.side_effect = [self.command, 8]
        with self.assertRaisesRegex(ValueError, "reservation.*requires review"):
            self.cancel("MANIFEST", "Count corrected", "TOKEN")
        self.ledger.assert_not_called()
        self.assertEqual(self.manifest.state, "Exception")

    def test_existing_dispatch_document_blocks_cancellation(self):
        self.manifest.dispatch_stock_entry = "STOCK-ENTRY"
        with self.assertRaisesRegex(ValueError, "no ERP document"):
            self.cancel("MANIFEST", "Count corrected", "TOKEN")
        self.ledger.assert_not_called()

    def test_supervisor_role_and_reason_are_required(self):
        self.profile.kanban_role = "Operator"
        with self.assertRaises(PermissionError):
            self.cancel("MANIFEST", "Count corrected", "TOKEN")
        self.profile.kanban_role = "Supervisor"
        with self.assertRaisesRegex(ValueError, "reason is required"):
            self.cancel("MANIFEST", "  ", "TOKEN")
        self.ledger.assert_not_called()
