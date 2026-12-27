"""Actual Certificate start/preview paths with offline stock and ERP Barcode adapters.

These are not native Bench, MariaDB-locking or physical kiosk acceptance results.
"""
import datetime
import importlib.util
import json
import sys
import unittest
from unittest.mock import Mock, patch

from cfg_kanban.tests.test_certificate_inputs import Harness, Row, RUN, INPUT, HU, DECL, ROOT


class Config(Row):
    def is_new(self):
        return not self.get("before")

    def get_doc_before_save(self):
        return self.get("before")


class TestPrintedItemBarcode(Harness):
    def setUp(self):
        super().setUp()
        self.profile.update(kanban_role="Operator", can_start=1, can_override=0)
        self.frappe.get_roles = lambda: ["Manufacturing Manager"]
        self.frappe.throw = lambda message, exc=ValueError, **kw: (_ for _ in ()).throw(exc(message))
        spec = importlib.util.spec_from_file_location("printed_item_barcode_subject", ROOT / "services/certificate_item_barcode.py")
        self.barcode = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.barcode)
        module_patch = patch.dict(sys.modules, {"cfg_kanban.services.certificate_item_barcode": self.barcode})
        module_patch.start(); self.addCleanup(module_patch.stop)
        import cfg_kanban.services as package
        package_patch = patch.object(package, "certificate_item_barcode", self.barcode, create=True)
        package_patch.start(); self.addCleanup(package_patch.stop)
        self.barcode.record = self.event
        self.count = 0
        self.master.update(control_type="Certificate Process", item_code="ITEM")
        self.data["CFG Kanban Master"]["CERT"].update(self.master)
        self.data["CFG Kanban Card"]["CARD"].update(kanban_master="CERT", card_type="Physical Batch Card")
        self.add("Item", "ITEM", item_name="Printed Bags", brand="Brand A", is_stock_item=1)
        self.add("Item Barcode", "EAN-A", barcode="0001234567890", parent="ITEM", parenttype="Item", parentfield="barcodes", uom="Carton")
        self.add("Item Barcode", "EAN-PACK", barcode="0001234567891", parent="ITEM", parenttype="Item", parentfield="barcodes", uom="Pack")
        self.add("Item Barcode", "OTHER-ITEM", barcode="9999", parent="OTHER", parenttype="Item", parentfield="barcodes", uom="Nos")
        self.stock("STOCK2", 100)
        def require(token, action=None, **kwargs):
            if token != "TOKEN" or not self.profile.get("can_start"):
                raise PermissionError("Invalid operator or action permission")
            return self.profile, self.session
        self.process.require_operator = require
        resolve = self.process.resolve_logistics_scan
        self.process.resolve_logistics_scan = lambda code: dict(identity_type="Handling Unit", name=code) if code in self.data[HU] else resolve(code)
        self.process.get_certificate_process_context = Mock(return_value={"run": {"status": "In Progress"}})

    def event(self, kind, **values):
        old = self.frappe.db.get_value("CFG Kanban Event", {"idempotency_key": values.get("idempotency_key")}, "name")
        if old:
            return self.frappe.get_doc("CFG Kanban Event", old)
        fields = dict(event_type=kind, event_datetime=datetime.datetime(2026, 12, 27, 10),
            reference_doctype=values.get("reference_doctype"), reference_name=values.get("reference_name"),
            operator=values.get("operator"), operator_session=values.get("operator_session"),
            user=values.get("terminal_user"), source_event_id=values.get("source_event_id"),
            idempotency_key=values.get("idempotency_key"), payload_json=json.dumps(values.get("payload"), default=str))
        return self.add("CFG Kanban Event", "BARCODE-EVENT-" + str(len(self.data.get("CFG Kanban Event", {}))), **fields)

    def enable(self, unified=True, shared=False, codes=""):
        self.master.update(certificate_process_require_item_barcode=1, certificate_process_shared_item_code=int(shared))
        self.data["CFG Kanban Master"]["CERT"].update(self.master)
        card = self.frappe.get_doc("CFG Kanban Card", "CARD")
        card.certificate_item_barcode_allowlist = codes
        card.certificate_print_variant = "Brand A / pouch"
        self.data["CFG Kanban Card"]["CARD"].update(card)
        self.run.db_set(dict(unified_inputs=int(unified), item_barcode_policy_json=self.barcode.release_policy(self.master, card)))

    def scan(self, code="0001234567890", token=None):
        self.count += 1
        return self.barcode.scan_item_barcode("CERT-CYCLE", code, token or "SCAN-" + str(self.count), "TOKEN")

    def preview(self, source="STOCK", qty=10, scanned=None, proof=None):
        args = dict(cycle_name="CERT-CYCLE", scan_value=source, qty=qty, operator_session_token="TOKEN",
            barcode_scan_event=scanned["scan_event"] if scanned else None, barcode_verification=proof)
        if self.data[RUN]["RUN"].unified_inputs:
            return self.subject.preview_certificate_input(**args)
        return self.barcode.preview_certificate_source(**args)

    def start_row(self, row, qty=None):
        values = dict(scan_value=row["scan_value"], qty=row["qty"] if qty is None else qty,
            source_identity=row["source_identity"], barcode_verification=row["barcode_verification"])
        return self.process.start_certificate_process("CERT-CYCLE", row["scan_value"], values["qty"], "START",
            "TOKEN", sources=[values] if self.data[RUN]["RUN"].unified_inputs else None,
            barcode_verification=values["barcode_verification"])

    def test_setting_off_preserves_both_existing_start_paths(self):
        for unified in (True, False):
            with self.subTest(unified=unified):
                self.data[RUN]["RUN"].update(unified_inputs=int(unified), status="Ready", start_fingerprint=None,
                                            item_barcode_policy_json=None)
                self.data[HU]["STOCK"].update(reserved_qty=0, available_qty=100)
                self.data[INPUT] = {}; self.ledger = {}
                self.process.start_certificate_process("CERT-CYCLE", "STOCK", 10, "START", "TOKEN")
                self.assertEqual(self.data[RUN]["RUN"].status, "In Progress")
                self.assertEqual(self.data[HU]["STOCK"].reserved_qty, 10)

    def test_missing_or_forged_evidence_blocks_both_paths_before_any_reservation(self):
        for unified in (True, False):
            self.enable(unified=unified)
            for proof in (None, "FAKE-EVENT", True):
                with self.subTest(unified=unified, proof=proof), self.assertRaises(ValueError):
                    self.process.start_certificate_process("CERT-CYCLE", "STOCK", 10, "START", "TOKEN",
                        sources=[dict(scan_value="STOCK", qty=10, barcode_verification=proof, verified=True)] if unified else None,
                        barcode_verification=proof)
            self.assertFalse(self.ledger); self.assertFalse(self.data[INPUT])
            self.assertEqual(self.data[RUN]["RUN"].status, "Ready")
        self.process._result_certificate_set.assert_not_called()

    def test_exact_barcode_and_source_start_both_paths_and_retries_do_not_reserve_twice(self):
        for unified in (True, False):
            with self.subTest(unified=unified):
                self.enable(unified=unified)
                row = self.preview(scanned=self.scan())
                self.start_row(row); self.start_row(row)
                self.assertEqual(self.data[HU]["STOCK"].reserved_qty, 10)
                saved = next(iter(self.data[INPUT].values())) if unified else self.data[RUN]["RUN"]
                evidence = json.loads(saved.item_barcode_evidence_json)
                self.assertEqual((evidence["barcode"], evidence["matched_item"]), ("0001234567890", "ITEM"))
                self.assertEqual((evidence["operator"], evidence["operator_session"]), ("EMP", "SESSION"))
                self.assertEqual(evidence["source"]["handling_unit"], "STOCK")
                self.assertTrue(evidence["verified_on"])
                self.data[RUN]["RUN"].update(status="Ready", start_fingerprint=None)
                self.data[HU]["STOCK"].update(reserved_qty=0, available_qty=100)
                self.data[INPUT] = {}; self.ledger = {}

    def test_wrong_brand_unknown_case_and_ambiguous_barcodes_are_rejected(self):
        self.enable()
        for code, message in (("9999", "expected Item"), ("1234567890", "Unknown"), ("CMD:D:2027-01-01", "not a command")):
            with self.subTest(code=code), self.assertRaisesRegex(ValueError, message): self.scan(code)
        self.add("Item Barcode", "CASE", barcode="AbC001", parent="ITEM", parenttype="Item", parentfield="barcodes")
        query = self.frappe.get_all
        def insensitive_catalog(doctype, *args, **kwargs):
            if doctype == "Item Barcode" and (kwargs.get("filters") or {}).get("barcode") == "ABC001":
                return [Row(self.data["Item Barcode"]["CASE"])]
            return query(doctype, *args, **kwargs)
        with patch.object(self.frappe, "get_all", side_effect=insensitive_catalog):
            with self.assertRaisesRegex(ValueError, "Unknown"): self.scan("ABC001")
        self.add("Item Barcode", "DUPLICATE", barcode="0001234567890", parent="OTHER", parenttype="Item", parentfield="barcodes")
        with self.assertRaisesRegex(ValueError, "Ambiguous"): self.scan()
        self.assertFalse(self.ledger); self.assertFalse(self.data[INPUT])

    def test_packaging_uom_and_leading_zeroes_do_not_change_quantity_or_stock_uom(self):
        self.enable()
        scanned = self.scan("0001234567891")
        row = self.preview(qty=7, scanned=scanned)
        self.assertEqual(row["item_barcode"], "0001234567891")
        self.start_row(row)
        claim = next(iter(self.data[INPUT].values()))
        self.assertEqual((claim.qty, claim.stock_uom), (7, "Nos"))
        self.assertEqual(self.data[HU]["STOCK"].reserved_qty, 7)

    def test_registered_gs1_text_is_matched_whole_without_ai_or_quantity_parsing(self):
        code = "010001234567890417271231\x1d10LOT-A"
        self.add("Item Barcode", "GS1", barcode=code, parent="ITEM", parenttype="Item", parentfield="barcodes", uom="Box")
        self.enable(shared=True, codes=code)
        row = self.preview(qty=3, scanned=self.scan(code))
        self.start_row(row)
        claim = next(iter(self.data[INPUT].values()))
        self.assertEqual(claim.qty, 3)
        self.assertEqual(json.loads(claim.item_barcode_evidence_json)["barcode"], code)

    def test_registered_noncommand_prefix_is_a_valid_item_identity(self):
        code = "CFG:ITEM:000123"
        self.add("Item Barcode", "PREFIX", barcode=code, parent="ITEM", parenttype="Item", parentfield="barcodes", uom="Nos")
        self.enable()
        row = self.preview(scanned=self.scan(code))
        self.start_row(row)
        self.assertEqual(self.data[HU]["STOCK"].reserved_qty, 10)

    def test_shared_item_requires_explicit_card_allowlist_and_rejects_other_print_same_item(self):
        with self.assertRaisesRegex(ValueError, "explicit|Approved Printed Item Barcodes"): self.enable(shared=True)
        self.enable(shared=True, codes="0001234567890")
        self.scan()
        with self.assertRaisesRegex(ValueError, "brand/print variant"): self.scan("0001234567891")
        self.assertFalse(self.ledger)

    def test_released_item_allowlist_and_gate_do_not_follow_later_master_card_edits(self):
        self.enable(shared=True, codes="0001234567890")
        self.data["CFG Kanban Master"]["CERT"].update(item_code="OTHER", certificate_process_require_item_barcode=0)
        self.data["CFG Kanban Card"]["CARD"].certificate_item_barcode_allowlist = "0001234567891"
        self.assertTrue(self.barcode.context(self.run)["required"])
        self.assertEqual(self.barcode.context(self.run)["expected_item"], "ITEM")
        self.scan()
        with self.assertRaisesRegex(ValueError, "brand/print variant"): self.scan("0001234567891")
        with self.assertRaisesRegex(ValueError, "expected Item"): self.scan("9999")

    def test_one_unverified_source_blocks_the_whole_selection_with_zero_reservations(self):
        self.enable()
        row = self.preview(scanned=self.scan())
        with self.assertRaises(ValueError):
            self.start([dict(scan_value="STOCK", qty=10, barcode_verification=row["barcode_verification"]),
                        dict(scan_value="STOCK2", qty=10)])
        self.assertFalse(self.ledger); self.assertFalse(self.data[INPUT])
        self.assertEqual(self.data[HU]["STOCK"].reserved_qty, 0)
        self.process._result_certificate_set.assert_not_called()

    def test_each_lot_needs_its_own_scan_and_quantity_edits_reuse_the_same_proof(self):
        self.enable()
        scanned = self.scan()
        first = self.preview(scanned=scanned)
        with self.assertRaisesRegex(ValueError, "source lot"): self.preview(source="STOCK2", scanned=scanned)
        checked = self.preview(qty=15, proof=first["barcode_verification"])
        self.assertEqual(checked["barcode_verification"], first["barcode_verification"])
        second = self.preview(source="STOCK2", scanned=self.scan())
        self.start([dict(scan_value="STOCK", qty=15, barcode_verification=first["barcode_verification"]),
                    dict(scan_value="STOCK2", qty=10, barcode_verification=second["barcode_verification"])])
        self.assertEqual(sum(row.qty for row in self.data[INPUT].values()), 25)
        self.assertEqual((self.data[HU]["STOCK"].reserved_qty, self.data[HU]["STOCK2"].reserved_qty), (15, 10))

    def test_saved_source_batch_change_invalidates_confirmation(self):
        self.enable()
        self.run.db_set("item_batch_controlled", 1)
        self.data[HU]["STOCK"].batch_no = "BATCH-A"
        row = self.preview(scanned=self.scan())
        self.data[HU]["STOCK"].batch_no = "BATCH-B"
        with self.assertRaisesRegex(ValueError, "Batch|source lot"): self.start_row(row)
        self.assertFalse(self.ledger); self.assertFalse(self.data[INPUT])

    def test_source_datetime_origin_is_compared_in_its_canonical_text_form(self):
        self.enable()
        self.data[HU]["STOCK"].packed_on = datetime.datetime(2026, 12, 27, 9, 10, 11, 123456)
        row = self.preview(scanned=self.scan())
        self.start_row(row)
        self.assertEqual(self.data[HU]["STOCK"].reserved_qty, 10)

    def test_actual_release_action_captures_the_card_rules_before_start(self):
        self.enable(shared=True, codes="0001234567890")
        self.add("CFG Kanban Cycle", "NEW-CYCLE", status="Requested", kanban_card="CARD", kanban_master="CERT")
        self.add("CFG Kanban Signal", "SIGNAL", kanban_master="CERT", kanban_cycle="NEW-CYCLE", kanban_card="CARD", requested_qty=100)
        self.data["Item"]["ITEM"].update(stock_uom="Nos", has_batch_no=0)
        with patch.object(self.capture, "release_schema", return_value='{}'):
            released = self.process.release_certificate_process("SIGNAL")
            retry = self.process.release_certificate_process("SIGNAL")
        self.assertEqual(released.name, retry.name)
        facts = self.barcode.policy(released)
        self.assertTrue(facts["required"])
        self.assertEqual(facts["allowlist"], ["0001234567890"])
        self.assertEqual(facts["expected_item"], "ITEM")
        self.assertFalse(self.ledger)

    def test_gated_single_source_rejects_nonfinite_or_nonpositive_quantities_before_reservation(self):
        self.enable(unified=False)
        row = self.preview(scanned=self.scan())
        for qty in (0, -1, "nan", "inf"):
            with self.subTest(qty=qty), self.assertRaises(ValueError): self.start_row(row, qty=qty)
        self.assertFalse(self.ledger)

    def test_historical_run_does_not_inherit_a_newly_enabled_master_gate(self):
        self.master.update(certificate_process_require_item_barcode=1)
        self.data["CFG Kanban Master"]["CERT"].update(self.master)
        self.assertFalse(self.barcode.required(self.run))
        self.start([dict(scan_value="STOCK", qty=10)])
        self.assertEqual(self.data[HU]["STOCK"].reserved_qty, 10)

    def test_gate_can_be_disabled_for_future_releases_without_losing_shared_item_classification(self):
        master = Config(self.master, certificate_process_require_item_barcode=0, certificate_process_shared_item_code=1)
        self.barcode.validate_master(master)
        self.assertFalse(json.loads(self.barcode.release_policy(master))["required"])

    def test_source_change_between_preview_and_locked_start_requires_a_new_check(self):
        self.enable()
        row = self.preview(scanned=self.scan())
        original = self.subject.resolve_source
        def changed(run, scan, lock=False):
            if lock and scan == "STOCK":
                self.data[HU]["STOCK"].origin_reference_name = "DIFFERENT-RECEIPT"
            return original(run, scan, lock=lock)
        with patch.object(self.subject, "resolve_source", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "source lot"): self.start_row(row)
        self.assertFalse(self.ledger); self.assertFalse(self.data[INPUT])

    def test_reused_bin_with_different_contents_cannot_reuse_its_previous_verification(self):
        self.enable()
        self.stock("BIN", 0, tag_kind="Reusable Container", reusable_container_role="Production Output Container")
        self.add("CFG Kanban Container Content", "LOAD", state="Loaded", container_handling_unit="BIN", content_handling_unit="STOCK")
        material = self.modules["cfg_kanban.services.operation_material_runs"]
        material._resolve_material_source = lambda scan: (self.frappe.get_doc(HU, self.data["CFG Kanban Container Content"]["LOAD"].content_handling_unit), self.frappe.get_doc(HU, "BIN"))
        self.modules["cfg_kanban.services.container_contents"].validate_production_container_location = Mock()
        sql = self.frappe.db.sql
        def membership(query, args=None, as_dict=False):
            if "from `tabCFG Kanban Container Content`" in query:
                return [Row(content_handling_unit=self.data["CFG Kanban Container Content"]["LOAD"].content_handling_unit)]
            return sql(query, args, as_dict=as_dict)
        self.frappe.db.sql = membership
        for unified in (True, False):
            self.enable(unified=unified)
            self.data["CFG Kanban Container Content"]["LOAD"].content_handling_unit = "STOCK"
            row = self.preview(source="BIN", scanned=self.scan())
            self.data["CFG Kanban Container Content"]["LOAD"].content_handling_unit = "STOCK2"
            with self.subTest(unified=unified), self.assertRaisesRegex(ValueError, "source lot|contents"): self.start_row(row)
        self.assertFalse(self.ledger); self.assertFalse(self.data[INPUT])

    def test_pending_declaration_can_be_verified_without_inventing_or_reserving_erp_stock(self):
        self.enable()
        row = self.preview(source="MESH", qty=10, scanned=self.scan())
        self.start_row(row)
        claim = next(iter(self.data[INPUT].values()))
        self.assertEqual(claim.status, "Pending ERP")
        self.assertFalse(self.ledger)
        self.assertFalse(self.data.get("Stock Entry"))
        self.assertEqual(json.loads(claim.item_barcode_evidence_json)["source"]["declaration"], "DECL")

    def test_progress_on_verified_lot_needs_no_more_barcode_scans(self):
        self.enable()
        row = self.preview(qty=10, scanned=self.scan())
        self.start_row(row)
        count = len([event for event in self.data["CFG Kanban Event"].values() if event.event_type == self.barcode.SCANNED])
        self.report(5, token="P1"); self.report(5, token="P2")
        after = len([event for event in self.data["CFG Kanban Event"].values() if event.event_type == self.barcode.SCANNED])
        self.assertEqual(after, count)
        self.assertEqual(self.data[RUN]["RUN"].good_qty, 10)

    def test_changed_source_after_start_blocks_new_progress_but_keeps_recorded_retry(self):
        self.enable()
        row = self.preview(qty=10, scanned=self.scan())
        self.start_row(row)
        self.report(5, token="P1")
        self.data[HU]["STOCK"].origin_reference_name = "OTHER-RECEIPT"
        self.report(5, token="P1")  # Acknowledgement replay must not inspect new physical work.
        with self.assertRaisesRegex(ValueError, "changed after Start"): self.report(5, token="P2")
        self.assertEqual(self.data[RUN]["RUN"].good_qty, 5)
        self.assertEqual(len(self.data["CFG Certificate Process Progress"]), 1)
        self.assertEqual(self.data[HU]["STOCK"].reserved_qty, 10)

    def test_new_progress_checks_its_used_lots_without_invalidating_an_unchanged_earlier_lot(self):
        self.enable()
        first = self.preview(qty=10, scanned=self.scan())
        second = self.preview(source="STOCK2", qty=10, scanned=self.scan())
        self.start([dict(scan_value="STOCK", qty=10, barcode_verification=first["barcode_verification"]),
                    dict(scan_value="STOCK2", qty=10, barcode_verification=second["barcode_verification"])])
        self.data[HU]["STOCK2"].origin_reference_name = "OTHER-RECEIPT"
        self.report(5, token="P1")
        with self.assertRaisesRegex(ValueError, "changed after Start"): self.report(6, token="P2")
        self.assertEqual(self.data[RUN]["RUN"].good_qty, 5)

    def test_exact_manufacture_binding_of_a_pending_lot_keeps_its_original_barcode_check(self):
        self.enable()
        row = self.preview(source="MESH", qty=10, scanned=self.scan())
        self.start_row(row)
        self.report(5, token="P1")
        self.post_source()
        self.report(5, token="P2")
        self.assertEqual(self.data[RUN]["RUN"].good_qty, 10)
        self.assertEqual(self.data[HU]["MADE"].reserved_qty, 10)
        self.assertEqual(sum(event.event_type == self.barcode.SCANNED for event in self.data["CFG Kanban Event"].values()), 1)

    def test_single_completion_cannot_use_a_changed_source_with_old_barcode_evidence(self):
        self.enable(unified=False)
        row = self.preview(qty=10, scanned=self.scan())
        self.start_row(row)
        self.data[RUN]["RUN"].progress_mode = "Single Completion"
        self.data[HU]["STOCK"].origin_reference_name = "OTHER-RECEIPT"
        with self.assertRaisesRegex(ValueError, "changed after Start"):
            self.process.complete_certificate_process("CERT-CYCLE", 10, event_token="FINISH", operator_session_token="TOKEN")
        self.assertFalse(self.data.get("Stock Entry"))

    def test_proof_from_another_session_run_or_operator_is_rejected(self):
        self.enable()
        row = self.preview(scanned=self.scan())
        event = self.data["CFG Kanban Event"][row["barcode_verification"]]
        for field, value in (("operator", "OTHER-EMP"), ("operator_session", "OTHER-SESSION"), ("reference_name", "OTHER-RUN")):
            before = event[field]; event[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "current operator session"): self.start_row(row)
            event[field] = before
        self.assertFalse(self.ledger)

    def test_scan_retries_are_idempotent_and_changed_payload_does_not_reuse_the_token(self):
        self.enable()
        first = self.scan(token="RETRY")
        self.assertEqual(self.scan(token="RETRY"), first)
        self.preview(scanned=first); self.preview(qty=15, scanned=first)
        events = list(self.data["CFG Kanban Event"].values())
        self.assertEqual(sum(row.event_type == self.barcode.SCANNED for row in events), 1)
        self.assertEqual(sum(row.event_type == self.barcode.VERIFIED for row in events), 1)
        with self.assertRaisesRegex(ValueError, "different evidence"): self.scan("0001234567891", token="RETRY")
        self.assertFalse(self.ledger)

    def test_current_barcode_registration_and_existing_stock_and_company_checks_remain_authoritative(self):
        self.enable()
        row = self.preview(scanned=self.scan())
        self.data["Item Barcode"]["EAN-A"].parent = "OTHER"
        with self.assertRaisesRegex(ValueError, "expected Item"): self.start_row(row)
        self.data["Item Barcode"]["EAN-A"].parent = "ITEM"
        self.modules["cfg_kanban.services.adhoc_tasks"].company_allowed.return_value = False
        with self.assertRaisesRegex(ValueError, "Company"): self.scan()
        self.modules["cfg_kanban.services.adhoc_tasks"].company_allowed.return_value = True
        self.data[HU]["STOCK"].available_qty = 0
        self.data[HU]["STOCK"].reserved_qty = 100
        with self.assertRaisesRegex(ValueError, "claimed elsewhere"): self.start_row(row)
        self.assertFalse(self.ledger)

    def test_missing_setup_and_unauthorized_configuration_changes_are_blocked(self):
        master = Config(self.master, certificate_process_require_item_barcode=1)
        self.frappe.get_roles = lambda: []
        with self.assertRaisesRegex(ValueError, "setup manager"): self.barcode.validate_master(master)
        self.frappe.get_roles = lambda: ["Stock Manager"]
        self.data["Item Barcode"] = {}
        with self.assertRaisesRegex(ValueError, "setup is missing"): self.barcode.validate_master(master)
        with self.assertRaisesRegex(ValueError, "setup is missing"): self.enable()

    def test_released_policy_and_accepted_evidence_are_immutable_on_desk_save(self):
        self.enable()
        before = Row(self.run)
        changed = Config(self.run, before=before)
        changed.item_barcode_policy_json = "{}"
        with self.assertRaisesRegex(ValueError, "immutable"): self.barcode.validate_run(changed, before)
        changed = Config(self.run, before=before, item_barcode_evidence_json='{"verified":true}')
        with self.assertRaisesRegex(ValueError, "immutable"): self.barcode.validate_run(changed, before)

    def test_snapshot_metadata_defaults_preserve_existing_masters_and_no_editable_runtime_barcode_field(self):
        root = ROOT / "cfg_kanban/doctype"
        master = json.loads((root / "cfg_kanban_master/cfg_kanban_master.json").read_text())
        fields = {row["fieldname"]: row for row in master["fields"]}
        self.assertEqual(fields[self.barcode.REQUIRE]["default"], "0")
        run = json.loads((root / "cfg_process_certificate_run/cfg_process_certificate_run.json").read_text())
        fields = {row["fieldname"]: row for row in run["fields"]}
        self.assertTrue(fields[self.barcode.POLICY]["read_only"])
        self.assertTrue(fields[self.barcode.EVIDENCE]["read_only"])
        self.assertEqual(self.barcode.context(self.run)["required"], False)


if __name__ == "__main__":
    unittest.main()
