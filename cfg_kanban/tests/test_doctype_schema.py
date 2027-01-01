import ast
import json
from pathlib import Path
from unittest import TestCase


ROOT = Path(__file__).resolve().parents[1] / "cfg_kanban" / "doctype"
APP_ROOT = Path(__file__).resolve().parents[1]


class TestDocTypeSchema(TestCase):
    def test_old_return_item_group_is_optional_admin_setting_with_all_as_blank_default(self):
        schema=json.loads((ROOT/'cfg_kanban_settings/cfg_kanban_settings.json').read_text())
        field=next(row for row in schema['fields'] if row['fieldname']=='old_return_item_group')
        self.assertEqual((field['fieldtype'],field['options']),('Link','Item Group'))
        self.assertFalse(field.get('reqd'));self.assertFalse(field.get('default'))
        self.assertIn('All Item Groups',field['description'])
        self.assertIn('old_return_item_group',schema['field_order'])

    def _schemas(self):
        for path in ROOT.glob("*/*.json"):
            yield path, json.loads(path.read_text())

    def test_every_standard_doctype_has_an_importable_controller_source(self):
        for path, schema in self._schemas():
            with self.subTest(doctype=schema.get("name"), path=path):
                self.assertTrue(
                    path.with_suffix(".py").is_file(),
                    f"Frappe cannot synchronize {schema.get('name')} without {path.stem}.py",
                )

    def test_search_fields_fit_frappe_schema_limit(self):
        for path, schema in self._schemas():
            with self.subTest(doctype=schema.get("name"), path=path):
                self.assertLessEqual(len(schema.get("search_fields") or ""), 140)

    def test_varchar_field_lengths_fit_frappe_v15_migration_limit(self):
        # frappe/database/schema.py DBTable.validate at v15.69.2 requires 1..1000.
        # Cover every explicit field length, not just the newly added URL fields.
        varchar_types = {"Data", "Link", "Dynamic Link", "Select", "Autocomplete",
                         "Color", "Icon", "Phone", "Read Only"}
        for path, schema in self._schemas():
            for field in schema.get("fields", []):
                if field.get("fieldtype") in varchar_types and field.get("length"):
                    with self.subTest(doctype=schema.get("name"), field=field.get("fieldname")):
                        length = field["length"]
                        self.assertIsInstance(length, int)
                        self.assertGreaterEqual(length, 1)
                        self.assertLessEqual(length, 1000,
                            "Frappe v15 cannot migrate varchar fields longer than 1000")

    def test_patch_file_declares_both_frappe_migration_phases(self):
        patches = (APP_ROOT / "patches.txt").read_text()
        self.assertIn("[pre_model_sync]", patches)
        self.assertIn("[post_model_sync]", patches)

    def test_workspace_exposes_operator_setup_and_console(self):
        workspace_path = (APP_ROOT / "cfg_kanban" / "workspace" / "cfg_kanban" /
                          "cfg_kanban.json")
        workspace = json.loads(workspace_path.read_text())
        links = {row.get("label"): row.get("link_to") for row in workspace["links"]}
        shortcuts = {row.get("label"): row.get("link_to") for row in workspace["shortcuts"]}
        self.assertEqual(links["Operator Profiles"], "CFG Kanban Operator Profile")
        self.assertEqual(links["Operator Sessions"], "CFG Kanban Operator Session")
        self.assertEqual(shortcuts["Production Operator Panel"], "kanban-operator")
        self.assertEqual(shortcuts["Service Task Panel"], "kanban-tasks")
        self.assertEqual(shortcuts["Logistics Operator Panel"], "kanban-logistics")
        self.assertEqual(shortcuts["Material Genealogy Explorer"],
                         "material-genealogy")
        self.assertEqual(shortcuts["Production Supervisor Action Center"],
                         "kanban-supervisor")
        self.assertEqual(shortcuts["Maintenance Register"],
                         "Kanban Maintenance Register")
        self.assertEqual(shortcuts["Operator Profiles"], "CFG Kanban Operator Profile")
        self.assertEqual(links["Logistics Routes"], "CFG Kanban Logistics Route")
        self.assertEqual(links["Customer Scan Points"], "CFG Kanban Customer Scan Point")
        self.assertEqual(links["Customer Delivery Sessions"],
                         "CFG Kanban Delivery Session")
        self.assertEqual(links["Customer Delivery Allocations"],
                         "CFG Kanban Delivery Allocation")
        self.assertEqual(links["Customer Delivery Proofs"],
                         "CFG Kanban Delivery Proof")
        self.assertEqual(links["Customer Return Cases"],
                         "CFG Kanban Return Case")
        self.assertEqual(links["Stock Tag Families"], "CFG Kanban Tag Family")
        self.assertEqual(links["Stock Tag Range Registries"],
                         "CFG Kanban Tag Range Registry")
        self.assertEqual(links["Operational Inventory Balance"],
                         "Kanban Operational Inventory Balance")
        self.assertEqual(shortcuts["Operational Inventory Balance"],
                         "Kanban Operational Inventory Balance")
        self.assertEqual(links["Container Content History"],
                         "CFG Kanban Container Content")
        self.assertEqual(links["Handling Unit Serial History"],
                         "CFG Kanban Handling Unit Serial")
        self.assertEqual(links["Movement Manifests"],
                         "CFG Kanban Movement Manifest")
        self.assertEqual(links["Route Reconciliations"],
                         "CFG Kanban Route Reconciliation")
        self.assertEqual(shortcuts["Route Reconciliations"],
                         "CFG Kanban Route Reconciliation")
        self.assertEqual(links["Material Trace Policies"],
                         "CFG Kanban Material Trace Policy")
        self.assertEqual(links["Process Certificate Types"],
                         "CFG Process Certificate Type")
        self.assertEqual(links["Process Certificate Sets"],
                         "CFG Process Certificate Set")
        self.assertEqual(links["Issued Process Certificates"],
                         "CFG Process Certificate")
        self.assertEqual(links["Native Stock Ledger"], "Stock Ledger")
        self.assertEqual(links["WIP Bin Pools"],
                         "CFG Kanban WIP Bin Pool")
        self.assertEqual(links["WIP Bin Reconciliations"],
                         "CFG Kanban WIP Bin Reconciliation")
        self.assertEqual(links["Loose WIP Usage"],
                         "CFG Kanban Loose WIP Usage")
        self.assertEqual(links["WIP Bin Control"], "Kanban WIP Bin Control")
        self.assertEqual(shortcuts["WIP Bin Control"], "Kanban WIP Bin Control")
        self.assertEqual(links["DocType Action Policies"],
                         "CFG Kanban DocType Action Policy")
        self.assertEqual(links["DocType Action Profiles"],
                         "CFG Kanban DocType Action Profile")
        self.assertEqual(links["DocType Action Runs"],
                         "CFG Kanban DocType Action Run")
        self.assertEqual(links["DocType Action Attempts"],
                         "CFG Kanban DocType Action Attempt")
        self.assertEqual(links["Supplier Receipt Dispositions"],
                         "CFG Kanban Receipt Disposition")
        self.assertEqual(links["Material Genealogy"],
                         "CFG Kanban Material Trace")
        self.assertEqual(links["Material Genealogy Explorer"],
                         "material-genealogy")
        self.assertEqual(
            {row["number_card_name"] for row in workspace["number_cards"]},
            {"Kanban Signals Awaiting Approval", "Kanban Open Exceptions",
             "Kanban Service Attention", "Kanban Logistics Attention"},
        )
        self.assertEqual(workspace["charts"][0]["chart_name"],
                         "Active Kanban Cycles by Status")
        content = json.loads(workspace["content"])
        self.assertEqual(content[0]["data"]["text"].split("<br>")[0],
                         '<span class="h4"><b>Operational Attention</b></span>')
        self.assertTrue(any(
            row.get("data", {}).get("shortcut_name") == "WIP Bin Control"
            for row in content
        ))

    def test_wip_bin_control_report_exposes_physical_and_runtime_state(self):
        report_root = (APP_ROOT / "cfg_kanban" / "report" /
                       "kanban_wip_bin_control")
        report = json.loads(
            (report_root / "kanban_wip_bin_control.json").read_text()
        )
        controller = (report_root / "kanban_wip_bin_control.py").read_text()
        client = (report_root / "kanban_wip_bin_control.js").read_text()

        self.assertEqual(report["report_type"], "Script Report")
        self.assertEqual(report["ref_doctype"], "CFG Kanban Handling Unit")
        self.assertIn("def _physical_bins", controller)
        self.assertIn("def _attach_runtime", controller)
        self.assertIn("CFG Kanban WIP Bin Reconciliation", controller)
        self.assertIn("Critical: Bin state and load status do not agree", controller)
        self.assertIn("Critical: More than one active load", controller)
        self.assertIn("Critical: Active load no longer matches", controller)
        self.assertIn("Configuration: Bin is not assigned", controller)
        self.assertIn("return _columns(), rows, None, _chart(rows), _summary(rows)",
                      controller)
        for fieldname in (
            "company", "reusable_container_role", "wip_bin_pool", "operation", "workstation",
            "wip_warehouse", "wip_bin_state", "load_status", "item_code",
            "attention_only", "include_unavailable",
        ):
            self.assertIn(f'fieldname: "{fieldname}"', client)

    def test_workspace_attention_widgets_are_standard_records(self):
        cards_root = APP_ROOT / "cfg_kanban" / "number_card"
        expected_cards = {
            "kanban_signals_awaiting_approval": ("CFG Kanban Signal", "Waiting Approval"),
            "kanban_open_exceptions": ("CFG Kanban Exception", "Acknowledged"),
            "kanban_service_attention": ("CFG Kanban Task", "Awaiting Verification"),
            "kanban_logistics_attention": ("CFG Kanban Movement Manifest", "Exception"),
        }
        for folder, (doctype, expected_filter) in expected_cards.items():
            card = json.loads((cards_root / folder / f"{folder}.json").read_text())
            self.assertEqual(card["doctype"], "Number Card")
            self.assertEqual(card["document_type"], doctype)
            self.assertTrue(card["is_standard"])
            self.assertIn(expected_filter, card["filters_json"])

        chart_path = (APP_ROOT / "cfg_kanban" / "dashboard_chart" /
                      "active_kanban_cycles_by_status" /
                      "active_kanban_cycles_by_status.json")
        chart = json.loads(chart_path.read_text())
        self.assertEqual(chart["document_type"], "CFG Kanban Cycle")
        self.assertEqual(chart["chart_type"], "Group By")
        self.assertEqual(chart["group_by_based_on"], "status")

    def test_supervisor_action_centre_exposes_visual_approval_queue(self):
        page_root = APP_ROOT / "cfg_kanban" / "page" / "kanban_supervisor"
        page = json.loads((page_root / "kanban_supervisor.json").read_text())
        roles = {row["role"] for row in page["roles"]}
        self.assertTrue({"Manufacturing Manager", "Purchase Manager", "System Manager"}
                        .issubset(roles))
        javascript = (page_root / "kanban_supervisor.js").read_text()
        self.assertIn("cfg_kanban.api.supervisor.get_action_centre", javascript)
        self.assertIn("cfg_kanban.api.operator.approve_signal", javascript)
        self.assertIn("cfg_kanban.api.operator.cancel_signal", javascript)
        api = (APP_ROOT / "api" / "supervisor.py").read_text()
        self.assertIn("def get_action_centre", api)
        self.assertIn('"Waiting Approval"', api)
        self.assertIn('"Awaiting Verification"', api)

    def test_master_backed_cards_expose_qr_print_actions(self):
        card_js = (APP_ROOT / "public" / "js" / "cfg_kanban_card.js").read_text()
        self.assertIn("const master_backed = Boolean(frm.doc.kanban_master)", card_js)
        self.assertIn('__("Print Card with QR")', card_js)
        self.assertIn('__("Replace Card Identity")', card_js)

        standard = json.loads((
            APP_ROOT / "cfg_kanban" / "print_format" /
            "cfg_kanban_standard_card" / "cfg_kanban_standard_card.json"
        ).read_text())
        operational = json.loads((
            APP_ROOT / "cfg_kanban" / "print_format" /
            "cfg_kanban_operational_card" / "cfg_kanban_operational_card.json"
        ).read_text())
        for print_format in (standard, operational):
            self.assertIn("STOCK TRANSFER", print_format["html"])
            self.assertIn("STOCK WITHDRAWAL", print_format["html"])

    def test_general_service_location_card_is_printable(self):
        card_js = (APP_ROOT / "public" / "js" / "cfg_kanban_card.js").read_text()
        self.assertIn('__("Print General Service Location Card")', card_js)
        self.assertIn('"CFG General Service Location Card"', card_js)

        print_format = json.loads((
            APP_ROOT / "cfg_kanban" / "print_format" /
            "cfg_general_service_location_card" /
            "cfg_general_service_location_card.json"
        ).read_text())
        self.assertEqual(print_format["doc_type"], "CFG Kanban Card")
        self.assertIn("GENERAL SERVICE LOCATION", print_format["html"])
        self.assertIn("get_qr_svg(doc.qr_code or doc.card_number", print_format["html"])

    def test_customer_scan_point_has_visible_printable_site_identity(self):
        schema = json.loads((
            ROOT / "cfg_kanban_customer_scan_point" /
            "cfg_kanban_customer_scan_point.json"
        ).read_text())
        fields = {row["fieldname"]: row for row in schema["fields"]}
        self.assertEqual(fields["identity_section"]["fieldtype"], "Section Break")
        self.assertTrue(fields["site_code"]["reqd"])
        self.assertTrue(fields["site_code"]["unique"])
        self.assertFalse(fields["site_code"].get("hidden", 0))

        javascript = (
            APP_ROOT / "public" / "js" /
            "cfg_kanban_customer_scan_point.js"
        ).read_text()
        self.assertIn('__("Print Customer Site QR")', javascript)
        self.assertIn('CFG Customer Site Card', javascript)

        print_format = json.loads((
            APP_ROOT / "cfg_kanban" / "print_format" /
            "cfg_customer_site_card" / "cfg_customer_site_card.json"
        ).read_text())
        self.assertEqual(print_format["doc_type"], "CFG Kanban Customer Scan Point")
        self.assertIn("get_qr_svg(doc.site_code", print_format["html"])
        self.assertIn("get_code128_svg(doc.site_code", print_format["html"])

    def test_material_genealogy_explorer_is_read_only_and_printable(self):
        page = json.loads((
            APP_ROOT / "cfg_kanban" / "page" / "material_genealogy" /
            "material_genealogy.json"
        ).read_text())
        self.assertEqual(page["name"], "material-genealogy")
        self.assertEqual({"Manufacturing Manager", "Stock Manager", "System Manager",
                          "CFG Kanban Stock User", "CFG Driver Route Operator", "Kanban Terminal"},
                         {row["role"] for row in page["roles"]})

        print_format = json.loads((
            APP_ROOT / "cfg_kanban" / "print_format" /
            "cfg_kanban_genealogy_report" / "cfg_kanban_genealogy_report.json"
        ).read_text())
        self.assertEqual(print_format["doc_type"], "CFG Kanban Handling Unit")
        self.assertEqual(print_format["name"], "CFG Kanban Genealogy Report")
        self.assertIn("get_genealogy_print_html", print_format["html"])
        renderer = (APP_ROOT / "services" / "genealogy_printing.py").read_text()
        self.assertIn("Exact Handling Unit", renderer)

        service = (APP_ROOT / "services" / "genealogy.py").read_text()
        self.assertIn("def get_handling_unit_genealogy", service)
        self.assertIn("evidence_level='Exact Handling Unit'", service)
        self.assertIn("MAX_NODES = 1000", (APP_ROOT / "services" / "genealogy_graph.py").read_text())
        self.assertNotIn("post_quantity_event", service)

        page_source = (
            APP_ROOT / "cfg_kanban" / "page" / "material_genealogy" /
            "material_genealogy.js"
        ).read_text()
        self.assertIn("Scan Any Physical Stock Tag", page_source)
        self.assertIn("Print Trace Report", page_source)
        self.assertIn("Reusable Container Episodes", renderer)
        self.assertIn("frappe.pages['material-genealogy'].on_page_show", page_source)
        self.assertIn("cfg_kanban_sync_genealogy_route", page_source)
        client = (APP_ROOT / "public" / "js" / "genealogy_client.js").read_text()
        self.assertIn("version===serial&&expected===identity()", client)
        self.assertIn("options.active()", client)

    def test_reusable_container_contents_are_immutable_physical_memberships(self):
        schema = json.loads((
            ROOT / "cfg_kanban_container_content" /
            "cfg_kanban_container_content.json"
        ).read_text())
        fields = {row["fieldname"]: row for row in schema["fields"]}
        self.assertTrue({
            "container_handling_unit", "content_handling_unit", "item_code",
            "batch_no", "qty", "stock_uom", "company", "warehouse",
            "loaded_on", "loaded_by", "load_event_key", "unloaded_on",
            "unloaded_by", "unload_event_key", "unload_reason",
        }.issubset(fields))
        self.assertEqual(fields["load_event_key"].get("unique"), 1)
        self.assertEqual(fields["unload_event_key"].get("unique"), 1)
        for permission in schema["permissions"]:
            self.assertFalse(permission.get("create", 0))
            self.assertFalse(permission.get("write", 0))
            self.assertFalse(permission.get("delete", 0))

        service = (APP_ROOT / "services" / "container_contents.py").read_text()
        self.assertIn("def load_content_tag", service)
        self.assertIn("def unload_content_tag", service)
        self.assertIn("def assert_not_loaded_in_container", service)
        self.assertIn("def active_container_contents", service)
        self.assertIn("def assert_container_not_in_open_manifest", service)
        self.assertNotIn("post_quantity_event", service)

        scan_api = (APP_ROOT / "api" / "scan.py").read_text()
        logistics_api = (APP_ROOT / "api" / "logistics.py").read_text()
        production_trace = (APP_ROOT / "services" / "production_trace.py").read_text()
        printing = (APP_ROOT / "services" / "printing.py").read_text()
        for source in (scan_api, logistics_api, production_trace, printing):
            self.assertTrue(
                "assert_not_loaded_in_container" in source or
                "assert_container_empty" in source
            )

        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        manifest_line = {
            row["fieldname"] for row in schemas["CFG Kanban Manifest Line"]["fields"]
        }
        self.assertTrue({"container_handling_unit", "container_visible_code"}.issubset(
            manifest_line
        ))
        self.assertIn("def _scan_dispatch_container", logistics_api)
        self.assertIn("def _scan_receipt_container", logistics_api)
        self.assertIn("def _validate_manifest_container_groups", logistics_api)
        feedback = (APP_ROOT / "integrations" / "logistics_feedback.py").read_text()
        self.assertIn("def _update_manifest_containers", feedback)

    def test_logistics_quantity_bin_uses_permanent_qr_without_child_tag(self):
        handling_unit = json.loads((
            ROOT / "cfg_kanban_handling_unit" / "cfg_kanban_handling_unit.json"
        ).read_text())
        fields = {row["fieldname"]: row for row in handling_unit["fields"]}
        roles = fields["reusable_container_role"]["options"].splitlines()
        self.assertIn("Logistics Quantity Bin", roles)
        self.assertIn(
            "Logistics Quantity Bin",
            fields["inventory_company"]["mandatory_depends_on"],
        )
        self.assertIn(
            "Logistics Quantity Bin",
            fields["current_warehouse"]["mandatory_depends_on"],
        )

        service = (
            APP_ROOT / "services" / "logistics_quantity_bins.py"
        ).read_text()
        self.assertIn("def load_quantity_into_bin", service)
        self.assertIn("def return_quantity_to_source", service)
        self.assertIn('event_type="Load into Container"', service)
        self.assertIn('event_type="Unload from Container"', service)
        self.assertIn('"virtual_content": 1', service)
        self.assertIn('"physical_container": container.name', service)
        self.assertIn("A Logistics Quantity Bin can hold only one Item, Batch and UOM", service)
        self.assertNotIn("split_to_unused_tag", service)
        self.assertNotIn("split_to_unused_child_tag", service)

        panel = (
            APP_ROOT / "cfg_kanban" / "page" / "kanban_logistics" /
            "kanban_logistics.js"
        ).read_text()
        self.assertIn('container.reusable_container_role === "Logistics Quantity Bin"', panel)
        self.assertIn('__("Load Quantity")', panel)
        self.assertIn('__("Return to Source")', panel)
        self.assertIn("cfg_kanban.services.logistics_quantity_bins", panel)

    def test_route_reconciliation_is_count_only_and_erp_authoritative(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        reconciliation = schemas["CFG Kanban Route Reconciliation"]
        fields = {row["fieldname"]: row for row in reconciliation["fields"]}
        self.assertTrue({
            "state", "company", "vehicle_warehouse", "vehicle_reference",
            "period_start", "period_end", "lines", "scans",
            "expected_line_count", "counted_line_count", "variance_line_count",
            "variance_exception", "resolution_notes",
            "correction_reference_doctype", "correction_reference",
            "idempotency_key",
        }.issubset(fields))
        self.assertEqual(fields["idempotency_key"].get("unique"), 1)
        self.assertEqual(fields["lines"]["options"],
                         "CFG Kanban Route Reconciliation Line")
        self.assertEqual(fields["scans"]["options"],
                         "CFG Kanban Route Reconciliation Scan")

        line_fields = {row["fieldname"] for row in
                       schemas["CFG Kanban Route Reconciliation Line"]["fields"]}
        self.assertTrue({
            "opening_qty", "movement_qty", "expected_closing_qty",
            "tagged_count_qty", "loose_count_qty", "counted_qty", "variance_qty",
        }.issubset(line_fields))
        scan_fields = {row["fieldname"] for row in
                       schemas["CFG Kanban Route Reconciliation Scan"]["fields"]}
        self.assertTrue({
            "handling_unit", "visible_code", "container_handling_unit",
            "container_visible_code", "item_code", "batch_no", "qty",
            "scanned_on", "scanned_by", "scan_event_key",
        }.issubset(scan_fields))

        service = (APP_ROOT / "services" / "route_reconciliation.py").read_text()
        for method in (
            "start_route_reconciliation", "scan_reconciliation_tag",
            "save_loose_counts", "evaluate_route_reconciliation",
            "close_route_reconciliation", "cancel_route_reconciliation",
        ):
            self.assertIn(f"def {method}", service)
        self.assertIn("`tabStock Ledger Entry`", service)
        self.assertIn("`tabSerial and Batch Entry`", service)
        self.assertIn("active_container_contents", service)
        self.assertIn('"Route Stock Variance"', service)
        self.assertNotIn("post_quantity_event", service)
        self.assertNotIn('"doctype": "Stock Entry"', service)
        self.assertNotIn('frappe.new_doc("Stock Entry")', service)

        event_fields = {row["fieldname"] for row in
                        schemas["CFG Kanban Event"]["fields"]}
        exception_fields = {row["fieldname"] for row in
                            schemas["CFG Kanban Exception"]["fields"]}
        self.assertIn("route_reconciliation", event_fields)
        self.assertIn("route_reconciliation", exception_fields)

        print_format = json.loads((
            APP_ROOT / "cfg_kanban" / "print_format" /
            "cfg_route_reconciliation_report" /
            "cfg_route_reconciliation_report.json"
        ).read_text())
        self.assertEqual(print_format["doc_type"],
                         "CFG Kanban Route Reconciliation")
        self.assertIn("ERPNext expected balance", print_format["html"])

    def test_exact_serial_membership_is_erp_referenced_and_auditable(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        serial_schema = schemas["CFG Kanban Handling Unit Serial"]
        fields = {row["fieldname"]: row for row in serial_schema["fields"]}
        self.assertTrue({
            "state", "handling_unit", "handling_unit_code", "serial_no",
            "active_serial_key", "item_code", "batch_no", "assigned_on",
            "assignment_reference_doctype", "assignment_reference_name",
            "assignment_reference_row", "assignment_key", "released_on",
            "release_reason", "release_reference_doctype", "release_reference_name",
        }.issubset(fields))
        self.assertEqual(fields["serial_no"]["options"], "Serial No")
        self.assertEqual(fields["active_serial_key"].get("unique"), 1)
        self.assertEqual(fields["assignment_key"].get("unique"), 1)
        for permission in serial_schema["permissions"]:
            self.assertFalse(permission.get("create", 0))
            self.assertFalse(permission.get("write", 0))
            self.assertFalse(permission.get("delete", 0))

        handling = {row["fieldname"] for row in
                    schemas["CFG Kanban Handling Unit"]["fields"]}
        trace_line = {row["fieldname"] for row in
                      schemas["CFG Kanban Material Trace Line"]["fields"]}
        self.assertIn("serial_count", handling)
        self.assertTrue({"serial_count", "serial_numbers_json"}.issubset(trace_line))

        service = (APP_ROOT / "services" / "serial_evidence.py").read_text()
        self.assertIn("def erp_row_serials", service)
        self.assertIn('"Serial and Batch Entry"', service)
        self.assertIn("def assign_serials", service)
        self.assertIn("def release_unit_serials", service)
        self.assertNotIn("post_quantity_event", service)

        receiving = (APP_ROOT / "api" / "receiving.py").read_text()
        feedback = (APP_ROOT / "integrations" / "purchase_feedback.py").read_text()
        self.assertIn("def void_cancelled_purchase_receipt_tags", receiving)
        self.assertIn("_assert_receipt_tag_untouched", receiving)
        self.assertIn("void_cancelled_purchase_receipt_tags(doc)", feedback)

        split_service = (APP_ROOT / "services" / "handling_unit_split.py").read_text()
        self.assertIn("def split_serials_to_child", split_service)
        self.assertIn("def merge_serial_child_to_parent", split_service)
        self.assertIn('event_type="Merge"', split_service)
        self.assertIn("transfer_selected_serials", split_service)
        self.assertIn("merge_child_serials", split_service)
        ledger_fields = {row["fieldname"]: row for row in
                         schemas["CFG Kanban Handling Unit Quantity Ledger"]["fields"]}
        self.assertIn("Merge", ledger_fields["event_type"]["options"].splitlines())

    def test_every_field_is_present_once_in_field_order(self):
        for path, schema in self._schemas():
            fields = [row["fieldname"] for row in schema.get("fields", [])]
            order = schema.get("field_order", [])
            self.assertEqual(len(fields), len(set(fields)), path)
            self.assertEqual(set(fields), set(order), path)
            self.assertEqual(len(order), len(set(order)), path)

    def test_child_table_targets_exist_and_are_child_doctypes(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        for path, schema in self._schemas():
            for field in schema.get("fields", []):
                if field.get("fieldtype") != "Table":
                    continue
                target = schemas.get(field.get("options"))
                self.assertIsNotNone(target, f"{path}: {field['fieldname']}")
                self.assertEqual(target.get("istable"), 1, f"{path}: {field['fieldname']}")

    def test_card_exposes_operation_and_print_audit_context(self):
        path = ROOT / "cfg_kanban_card" / "cfg_kanban_card.json"
        schema = json.loads(path.read_text())
        fields = {row["fieldname"] for row in schema["fields"]}
        required = {"operation", "workstation", "handoff_mode", "stock_uom",
                    "source_warehouse", "destination_warehouse",
                    "last_printed_on", "last_printed_by"}
        self.assertTrue(required.issubset(fields))

        by_name = {row["fieldname"]: row for row in schema["fields"]}
        for fieldname in ("card_type", "item_code", "current_state"):
            self.assertEqual(by_name[fieldname].get("in_list_view"), 1)
            self.assertEqual(by_name[fieldname].get("in_standard_filter"), 1)

    def test_parallel_execution_fields_are_present(self):
        execution_path = ROOT / "cfg_kanban_process_execution" / "cfg_kanban_process_execution.json"
        execution_fields = {row["fieldname"] for row in json.loads(execution_path.read_text())["fields"]}
        self.assertTrue({"operation_summary", "lane_sequence", "execution_mode",
                         "allocated_qty", "destination_operation", "job_card"}
                        .issubset(execution_fields))

        summary_path = ROOT / "cfg_kanban_operation_summary" / "cfg_kanban_operation_summary.json"
        summary = json.loads(summary_path.read_text())
        summary_fields = {row["fieldname"] for row in summary["fields"]}
        self.assertEqual(summary["name"], "CFG Kanban Operation Summary")
        self.assertTrue({"summary_key", "kanban_cycle", "operation", "execution_mode",
                         "target_qty", "allocated_qty", "good_qty", "released_qty",
                         "execution_count", "completed_execution_count"}
                        .issubset(summary_fields))

    def test_runtime_allocation_traceability_fields_are_present(self):
        cycle_path = ROOT / "cfg_kanban_cycle" / "cfg_kanban_cycle.json"
        cycle_fields = {row["fieldname"] for row in json.loads(cycle_path.read_text())["fields"]}
        self.assertTrue({"nominal_card_qty", "effective_cycle_qty", "available_input_qty",
                         "short_cycle_reason", "selected_job_card", "runtime_allocation"}
                        .issubset(cycle_fields))
        allocation_path = ROOT / "cfg_kanban_runtime_allocation" / "cfg_kanban_runtime_allocation.json"
        allocation_fields = {row["fieldname"] for row in json.loads(allocation_path.read_text())["fields"]}
        self.assertTrue({"kanban_cycle", "kanban_card", "work_order", "job_card",
                         "nominal_card_qty", "remaining_job_card_qty", "available_input_qty",
                         "effective_qty", "short_cycle_reason", "selection_method",
                         "recommended_job_card", "override_reason", "operator_confirmation"}
                        .issubset(allocation_fields))

    def test_job_card_automation_settings_are_explicit(self):
        settings_path = ROOT / "cfg_kanban_settings" / "cfg_kanban_settings.json"
        settings = json.loads(settings_path.read_text())
        fields = {row["fieldname"] for row in settings["fields"]}
        self.assertTrue({"auto_start_job_card", "auto_submit_job_card"}.issubset(fields))

    def test_signal_list_and_cancellation_fields_are_present(self):
        path = ROOT / "cfg_kanban_signal" / "cfg_kanban_signal.json"
        schema = json.loads(path.read_text())
        by_name = {row["fieldname"]: row for row in schema["fields"]}
        for fieldname in ("status", "item_code", "requested_qty", "requested_on"):
            self.assertEqual(by_name[fieldname].get("in_list_view"), 1)
        for fieldname in ("status", "item_code", "requested_on", "signal_type", "priority"):
            self.assertEqual(by_name[fieldname].get("in_standard_filter"), 1)
        self.assertTrue({"cancellation_reason", "cancelled_on", "cancelled_by"}.issubset(by_name))

    def test_purchase_replenishment_schema_is_explicit(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        master = {row["fieldname"]: row for row in schemas["CFG Kanban Master"]["fields"]}
        self.assertIn("Purchase Replenishment", master["control_type"]["options"].splitlines())
        self.assertTrue({"default_supplier", "supplier_pack_size", "minimum_order_qty",
                         "purchase_order_multiple", "auto_submit_material_request",
                         "purchase_execution_mode", "master_auto_submit_po_value_limit",
                         "receipt_posting_mode", "allow_partial_receipt",
                         "over_receipt_tolerance_pct", "rejected_warehouse", "purchase_uom",
                         "purchase_uom_conversion_factor", "purchase_replenishment_qty"}
                        .issubset(master))
        self.assertEqual(master["stock_uom"].get("read_only"), 1)
        cycle = {row["fieldname"] for row in schemas["CFG Kanban Cycle"]["fields"]}
        self.assertTrue({"supplier", "material_request", "purchase_order",
                         "purchase_order_item", "latest_purchase_receipt", "ordered_qty",
                         "received_qty", "outstanding_qty", "purchase_status", "purchase_uom",
                         "purchase_uom_conversion_factor", "requested_purchase_qty",
                         "requested_stock_qty", "ordered_purchase_qty", "ordered_stock_qty",
                         "received_purchase_qty", "received_stock_qty",
                         "outstanding_purchase_qty", "outstanding_stock_qty",
                         "delivered_purchase_qty", "accepted_purchase_qty",
                         "rejected_purchase_qty", "rejected_open_purchase_qty",
                         "concession_purchase_qty", "usable_fulfilment_purchase_qty",
                         "purchase_short_closed_qty", "receipt_disposition_status"}.issubset(cycle))
        disposition = {row["fieldname"] for row in
                       schemas["CFG Kanban Receipt Disposition"]["fields"]}
        self.assertTrue({"kanban_cycle", "purchase_receipt", "purchase_receipt_item",
                         "rejected_warehouse", "delivered_qty", "accepted_qty",
                         "rejected_qty", "returned_rejected_qty", "open_rejected_qty",
                         "disposition", "status", "resolution_doctype",
                         "resolution_document", "approved_concession_qty",
                         "disposed_qty", "decision_reason"}.issubset(disposition))
        commands = next(row for row in schemas["CFG ERP Command"]["fields"]
                        if row["fieldname"] == "command_type")["options"].splitlines()
        self.assertIn("Create Material Request", commands)
        self.assertIn("Create Purchase Order", commands)
        self.assertIn("Create Purchase Receipt", commands)

    def test_inventory_threshold_replenishment_contract_is_explicit(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        master = {row["fieldname"]: row for row in schemas["CFG Kanban Master"]["fields"]}
        self.assertTrue({
            "enable_inventory_threshold_trigger", "inventory_balance_source",
            "inventory_threshold_source", "inventory_reorder_point_qty", "inventory_target_qty",
            "inventory_max_cards_per_run", "last_threshold_check_on",
            "last_observed_balance_qty", "last_threshold_result",
        }.issubset(master))
        self.assertEqual(master["inventory_balance_source"].get("read_only"), 1)
        self.assertIn(
            "ERPNext Warehouse Reorder Level",
            master["inventory_threshold_source"]["options"].splitlines(),
        )

        signal = {row["fieldname"]: row for row in schemas["CFG Kanban Signal"]["fields"]}
        self.assertTrue({
            "trigger_source", "balance_source", "observed_balance_qty",
            "reorder_point_qty", "target_stock_qty",
        }.issubset(signal))
        self.assertIn("Inventory Threshold", signal["trigger_source"]["options"].splitlines())

        service = (APP_ROOT / "services" / "inventory_threshold.py").read_text()
        self.assertIn("def evaluate_inventory_thresholds", service)
        self.assertIn("def evaluate_master_now", service)
        self.assertIn("ERPNext Projected Quantity", service)
        self.assertIn("Kanban Operational Inventory", service)
        self.assertIn("def get_threshold_configuration", service)
        self.assertIn("OPEN_SIGNAL_STATES", service)

        hooks = (APP_ROOT / "hooks.py").read_text()
        self.assertIn(
            "cfg_kanban.services.inventory_threshold.evaluate_inventory_thresholds",
            hooks,
        )

        settings = {row["fieldname"]: row for row in
                    schemas["CFG Kanban Settings"]["fields"]}
        self.assertTrue({"maximum_purchase_automation", "maximum_auto_submit_po_value"}
                        .issubset(settings))

    def test_logistics_foundation_schema_is_additive(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        self.assertTrue({
            "CFG Kanban Logistics Route",
            "CFG Kanban Customer Scan Point",
            "CFG Kanban Tag Family",
            "CFG Kanban Tag Range Registry",
            "CFG Kanban Tag Identity",
            "CFG Kanban Handling Unit Quantity Ledger",
        }.issubset(schemas))

        route = {row["fieldname"]: row for row in
                 schemas["CFG Kanban Logistics Route"]["fields"]}
        self.assertTrue({"source_company", "source_warehouse", "destination_company",
                         "destination_warehouse", "internal_customer", "internal_supplier",
                         "selling_price_list", "buying_price_list", "handover_mode",
                         "auto_submit_dispatch_dn", "auto_submit_receipt_pr",
                         "billing_frequency"}.issubset(route))

        site = {row["fieldname"]: row for row in
                schemas["CFG Kanban Customer Scan Point"]["fields"]}
        self.assertTrue({"site_code", "opaque_token", "selling_company", "customer",
                         "customer_address", "proof_policy", "require_signature",
                         "require_photo", "require_gps"}.issubset(site))

        family = {row["fieldname"]: row for row in
                  schemas["CFG Kanban Tag Family"]["fields"]}
        self.assertEqual(family["identities"]["options"], "CFG Kanban Tag Identity")
        self.assertEqual(family["family_code"]["label"], "Preprinted Main Tag Code")
        self.assertEqual(family["issued_company"].get("reqd"), 1)
        self.assertEqual(family["range_registry"]["options"],
                         "CFG Kanban Tag Range Registry")
        self.assertEqual(family["range_registry"].get("read_only"), 1)
        self.assertIn("child_separator", family)
        registry = {row["fieldname"]: row for row in
                    schemas["CFG Kanban Tag Range Registry"]["fields"]}
        self.assertTrue({"registry_code", "active", "issued_company", "prefix",
                         "start_number", "end_number", "number_width",
                         "child_separator", "child_count", "first_main_code",
                         "last_main_code", "total_main_tags",
                         "potential_identity_count", "materialized_count",
                         "last_materialized_tag", "last_materialized_on"}
                        .issubset(registry))
        self.assertEqual(schemas["CFG Kanban Tag Identity"].get("istable"), 1)
        identity = {row["fieldname"]: row for row in
                    schemas["CFG Kanban Tag Identity"]["fields"]}
        self.assertEqual(identity["opaque_token"]["label"], "Internal UUID Alias")
        self.assertEqual(identity["opaque_token"].get("hidden"), 1)

    def test_handling_unit_has_ledger_backed_logistics_identity(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        handling = {row["fieldname"]: row for row in
                    schemas["CFG Kanban Handling Unit"]["fields"]}
        self.assertTrue({"tag_kind", "tag_family", "parent_handling_unit",
                         "tag_range_registry",
                         "root_handling_unit", "child_index", "inventory_company",
                         "current_warehouse", "physical_custodian", "packed_on",
                         "expiry_date", "original_qty", "current_qty", "reserved_qty",
                         "available_qty", "identity_state", "movement_state",
                         "quality_state"}.issubset(handling))
        self.assertFalse(handling["kanban_cycle"].get("reqd", 0))
        self.assertEqual(
            handling["handling_unit_id"]["label"],
            "Preprinted Tag / Handling Unit ID",
        )
        self.assertEqual(handling["opaque_token"]["label"], "Internal UUID Alias")
        self.assertIn("tag_kind!='Reusable Container'",
                      handling["inventory_company"]["mandatory_depends_on"])
        self.assertIn("tag_kind!='Reusable Container'",
                      handling["current_warehouse"]["mandatory_depends_on"])
        self.assertIn("tag_kind!='Reusable Container'",
                      handling["item_code"]["mandatory_depends_on"])
        self.assertIn("tag_kind!='Reusable Container'",
                      handling["stock_uom"]["mandatory_depends_on"])
        self.assertEqual(handling["current_warehouse"]["read_only_depends_on"],
                         "eval:!doc.__islocal")
        self.assertTrue({"origin_reference_doctype", "origin_reference_name",
                         "origin_reference_row", "activation_key"}.issubset(handling))
        self.assertEqual(handling["origin_reference_name"]["fieldtype"], "Dynamic Link")
        self.assertEqual(handling["origin_reference_name"]["options"],
                         "origin_reference_doctype")
        self.assertTrue(handling["activation_key"]["unique"])

        ledger = {row["fieldname"]: row for row in
                  schemas["CFG Kanban Handling Unit Quantity Ledger"]["fields"]}
        self.assertTrue({"idempotency_key", "source_handling_unit",
                         "destination_handling_unit", "source_qty_delta",
                         "destination_qty_delta", "source_reserved_delta",
                         "destination_reserved_delta", "source_company",
                         "destination_company", "source_warehouse",
                         "destination_warehouse"}.issubset(ledger))
        for permission in schemas["CFG Kanban Handling Unit Quantity Ledger"]["permissions"]:
            self.assertFalse(permission.get("create", 0))
            self.assertFalse(permission.get("write", 0))
            self.assertFalse(permission.get("delete", 0))

    def test_reusable_container_skips_stock_tag_identity_binding(self):
        doctype_root = ROOT / "cfg_kanban_handling_unit"
        controller = (doctype_root / "cfg_kanban_handling_unit.py").read_text()
        form_script = (APP_ROOT / "public" / "js" /
                       "cfg_kanban_handling_unit.js").read_text()
        self.assertIn('if self.tag_kind != "Reusable Container" and not self.get("virtual_content") and not self.get("loose_tag"):\n            self._bind_tag_identity()',
                      controller)
        self.assertIn('if (frm.doc.tag_kind === "Reusable Container") return;',
                      form_script)
        self.assertIn("_clear_stock_tag_identity", controller)

    def test_reusable_container_card_uses_loaded_content_quantity(self):
        service = (APP_ROOT / "services" / "container_contents.py").read_text()
        panel = (APP_ROOT / "cfg_kanban" / "page" / "kanban_logistics" /
                 "kanban_logistics.js").read_text()
        form = (APP_ROOT / "public" / "js" /
                "cfg_kanban_handling_unit.js").read_text()
        self.assertIn('"content_summary": content_summary', service)
        self.assertIn("def _summarize_current_contents", service)
        self.assertIn("live_current_qty", service)
        self.assertIn("Loaded Content Quantity", panel)
        self.assertIn("Loaded Batch", panel)
        self.assertIn("container_batches", panel)
        self.assertIn("container_quantity", panel)
        self.assertIn("show_container_content_quantity(frm)", form)
        self.assertIn("Loaded contents: {0} ({1} Stock Tags)", form)
        self.assertIn("Loaded batch: {0}", form)
        print_format = json.loads((
            APP_ROOT / "cfg_kanban" / "print_format" /
            "cfg_kanban_handling_unit_tag" /
            "cfg_kanban_handling_unit_tag.json"
        ).read_text())
        self.assertIn("LIVE CONTENTS", print_format["html"])
        self.assertIn("SCAN CARD FOR QUANTITY", print_format["html"])

    def test_material_trace_policy_keeps_physical_tags_optional(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        policy = {row["fieldname"]: row for row in
                  schemas["CFG Kanban Material Trace Policy"]["fields"]}
        self.assertEqual(
            policy["trace_level"]["options"].splitlines(),
            ["ERP Document Only", "Batch Pool", "Exact Handling Unit"],
        )
        for fieldname in ("receiving_tag_policy", "production_input_tag_policy",
                          "production_output_tag_policy", "warehouse_transfer_tag_policy"):
            self.assertEqual(
                policy[fieldname]["options"].splitlines(),
                ["No Physical Tag", "Optional Physical Tag", "Required Physical Tag"],
            )
            self.assertEqual(policy[fieldname]["default"], "No Physical Tag")

        trace_service = (APP_ROOT / "services" / "trace_policy.py").read_text()
        self.assertIn('"policy_source": "Default ERP-only behavior"', trace_service)
        self.assertIn('"trace_level": "ERP Document Only"', trace_service)
        self.assertIn('"receiving_tag_policy": NO_TAG', trace_service)

    def test_purchase_receipt_tag_activation_is_erp_confirmed_and_bounded(self):
        hooks = (APP_ROOT / "hooks.py").read_text()
        api = (APP_ROOT / "api" / "receiving.py").read_text()
        form = (APP_ROOT / "public" / "js" / "purchase_receipt.js").read_text()
        self.assertIn('"Purchase Receipt": "public/js/purchase_receipt.js"', hooks)
        self.assertIn("receipt.docstatus != 1", api)
        self.assertIn("qty > remaining + 0.000001", api)
        self.assertIn('"origin_reference_doctype": "Purchase Receipt"', api)
        self.assertIn("activation_key = canonical_key", api)
        self.assertIn("Tag Family {tag_family} is inactive", api)
        self.assertIn(
            'identity.get("identity_type") == "Registered Tag Identity"', api
        )
        self.assertIn("Tag Received Material", form)
        self.assertIn("No Physical Tag remain valid ERPNext warehouse stock", form)
        self.assertIn('"tagging_ready": not blocking_reason', api)
        self.assertIn('"tagging_status": "Ready to tag"', api)
        self.assertIn("Every receipt row is listed", form)
        self.assertIn('fieldname: "row_guidance"', form)
        self.assertIn("Review Tag Activation", form)
        self.assertIn("Confirm and Activate Tag", form)
        self.assertIn("def void_purchase_receipt_tag", api)
        self.assertIn("_assert_receipt_tag_untouched(unit, expected_warehouse)", api)
        self.assertIn('"Revoked"', api)
        self.assertIn("Void Wrong Receipt Tag", form)
        self.assertIn("ignore_permissions=True", api)
        self.assertIn("def _existing_activation_result", api)
        self.assertIn("was {disposition} and cannot be reused", api)
        self.assertIn("Recorded reason: {reason}", api)
        self.assertIn("Rescanning it cannot change the quantity", api)
        self.assertIn('result["idempotent_replay"] = True', api)
        self.assertIn("no quantity changed", form)
        repack = (APP_ROOT / "services" / "receipt_repack.py").read_text()
        handling_form = (APP_ROOT / "public" / "js" /
                         "cfg_kanban_handling_unit.js").read_text()
        self.assertIn("def get_receipt_repack_plan", repack)
        self.assertIn("def repack_receipt_quantity", repack)
        self.assertIn('event_type="Split"', repack)
        self.assertIn('destination.flags.skip_initial_ledger = True', repack)
        self.assertIn("Receipt-Time Split / Repack", form)
        self.assertIn("Receipt-Time Split / Repack", handling_form)
        self.assertIn("I checked both physical tags and the quantity", form)
        transfer = (APP_ROOT / "services" / "tag_to_tag_transfer.py").read_text()
        self.assertIn("def get_tag_to_tag_transfer_plan", transfer)
        self.assertIn("def transfer_between_active_tags", transfer)
        self.assertIn('event_type="Merge"', transfer)
        self.assertIn("Same-warehouse active-tag quantity transfer", transfer)
        self.assertIn("Transfer Quantity to Active Tag", form)
        self.assertIn("Transfer Quantity to Active Tag", handling_form)
        self.assertIn("I checked both active tags and the physical quantity", form)
        install = (APP_ROOT / "install.py").read_text()
        self.assertIn('"Stock Retagging"', install)
        auth = (APP_ROOT / "services" / "retagging_auth.py").read_text()
        self.assertIn("STOCK_RETAGGING_RESPONSIBILITY", auth)
        self.assertIn("def authorize_stock_retagging", auth)
        self.assertIn("def split_to_unused_tag", transfer)
        self.assertIn("def get_child_tag_split_plan", transfer)
        self.assertIn("def split_to_unused_child_tag", transfer)
        self.assertIn("Stock Tag Split to Detachable Child", transfer)
        self.assertIn("belongs to Tag Family", transfer)
        self.assertIn("Serial-controlled tags require an exact-serial transfer workflow", transfer)
        logistics_api = (APP_ROOT / "api" / "logistics.py").read_text()
        logistics_panel = (APP_ROOT / "cfg_kanban" / "page" / "kanban_logistics" /
                           "kanban_logistics.js").read_text()
        self.assertIn('result["can_retag"]', logistics_api)
        self.assertIn("Split to New Main Tag", logistics_panel)
        self.assertIn("Split to Detachable Child", logistics_panel)
        self.assertIn('open_stock_retagging_dialog("child")', logistics_panel)
        self.assertIn("Move to Active Tag", logistics_panel)
        self.assertIn("operator_session_token: state.token", logistics_panel)
        self.assertNotIn(
            ".filter((row) => row.tagging_available && row.remaining_stock_qty",
            form,
        )

    def test_production_material_trace_is_stock_entry_confirmed(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        self.assertIn("CFG Kanban Material Trace", schemas)
        self.assertIn("CFG Kanban Material Trace Line", schemas)
        trace = {row["fieldname"]: row for row in
                 schemas["CFG Kanban Material Trace"]["fields"]}
        self.assertEqual(trace["lines"]["options"], "CFG Kanban Material Trace Line")
        self.assertTrue({"status", "company", "purpose", "stock_entry_reference",
                         "stock_entry", "work_order",
                         "kanban_cycle", "confirmed_on", "confirmed_by", "reversed_on",
                         "reversed_by", "abandoned_on", "abandoned_by",
                         "abandon_reason"}.issubset(trace))
        self.assertTrue(trace["stock_entry"]["unique"])
        self.assertEqual(schemas["CFG Kanban Material Trace Line"].get("istable"), 1)

        line = {row["fieldname"]: row for row in
                schemas["CFG Kanban Material Trace Line"]["fields"]}
        self.assertTrue({"direction", "status", "stock_entry_detail", "item_code",
                         "batch_no", "warehouse", "qty", "stock_uom", "trace_policy",
                         "handling_unit", "pending_tag_code", "reservation_ledger",
                         "confirmation_ledger", "reversal_ledger"}.issubset(line))

        hooks = (APP_ROOT / "hooks.py").read_text()
        feedback = (APP_ROOT / "integrations" / "erp_feedback.py").read_text()
        service = (APP_ROOT / "services" / "production_trace.py").read_text()
        form = (APP_ROOT / "public" / "js" / "stock_entry.js").read_text()
        self.assertIn('"Stock Entry": "public/js/stock_entry.js"', hooks)
        self.assertIn("validate_stock_entry_trace(doc)", feedback)
        self.assertIn("confirm_stock_entry_trace(doc)", feedback)
        self.assertIn("reverse_stock_entry_trace(doc)", feedback)
        # Hook chains may contain several validators. Inspect their structure rather
        # than requiring a scalar string (logistics already adds a second hook).
        events = next(ast.literal_eval(node.value) for node in ast.parse(hooks).body
                      if isinstance(node, ast.Assign)
                      and any(isinstance(target, ast.Name) and target.id == "doc_events"
                              for target in node.targets))
        self.assertIn("cfg_kanban.integrations.erp_feedback.prepare_stock_entry",
                      events["Stock Entry"]["before_validate"])
        self.assertEqual(events["Stock Entry"]["before_submit"], [
            "cfg_kanban.services.logistics_stock_identity.validate_logistics_document",
            "cfg_kanban.services.material_quantity_control.validate_material_variance",
            "cfg_kanban.integrations.erp_feedback.validate_stock_entry",
            "cfg_kanban.services.certificate_inputs.validate_repack",
            "cfg_kanban.services.certificate_data.validate_repack_capture",
        ])
        self.assertIn("def prepare_stock_entry(", feedback)
        self.assertIn("def get_stock_entry_kanban_context(", feedback)
        self.assertIn("def _cycle_for_work_order(", feedback)
        self.assertIn('{"work_order": work_order}, "name"', feedback)
        self.assertIn('"Job Card", job_card, ["cfg_kanban_cycle", "work_order"]',
                      feedback)
        self.assertIn('EMPTY_LINK_VALUES = {"", "none", "null", "undefined"}',
                      feedback)
        self.assertIn('event_type="Production Consume"', service)
        self.assertIn('event_type="Production Output Reversal"', service)
        self.assertIn("Serial and Batch Entry", service)
        self.assertIn("A physical tag cannot be split across two Warehouses", service)
        self.assertIn("def _resolve_input_row(", service)
        self.assertIn("def _bind_scanned_input_batch(", service)
        self.assertIn('"Production Input Batch Bound"', service)
        self.assertIn('{"use_serial_batch_fields": 1, "batch_no": scanned_batch}', service)
        self.assertIn("def _input_row_mismatch_message(", service)
        self.assertIn("Tag values:", service)
        self.assertIn("validate_production_container_location(container, content)", service)
        self.assertIn("is not in the", service)
        self.assertIn("remaining Stock Entry input list", service)
        self.assertIn("exists in the remaining input list, but scanned", service)
        self.assertIn("def abandon_draft_trace(", service)
        self.assertIn("Discard Entire Draft Trace", form)
        self.assertIn("No Physical Tag rows remain normal ERPNext stock", form)
        self.assertIn("populate_kanban_production_context(frm)", form)
        self.assertIn("get_stock_entry_kanban_context", form)

        operator_api = (APP_ROOT / "api" / "operator.py").read_text()
        operator_panel = (APP_ROOT / "cfg_kanban" / "page" / "kanban_operator" /
                          "kanban_operator.js").read_text()
        self.assertIn("def _production_stock_entries(", operator_api)
        self.assertIn('"production_stock_entries": production_stock_entries', operator_api)
        self.assertIn("def _authorize_trace_access(", service)
        self.assertIn("def _operation_card_controls_entry(", service)
        self.assertIn("operator_session_token", service)
        self.assertIn("Scan Material Tags", operator_panel)
        self.assertIn("Camera Scan Input Tag", operator_panel)
        self.assertIn("Camera Scan Output Tag", operator_panel)
        self.assertIn("item_row: null", operator_panel)
        self.assertIn("CFG:CMD:SCAN_MATERIALS", operator_panel)
        self.assertIn("CFG:CMD:SUBMIT_MATERIALS", operator_panel)
        self.assertIn("CFG:SELECT:", operator_panel)
        self.assertIn("operator_session_token: state.session_token", operator_panel)

        self.assertIn("def reconcile_physical_production_cycle(", feedback)
        self.assertIn("def _submitted_finished_goods_qty(", feedback)
        self.assertIn('getattr(doc, "doctype", None) != "Stock Entry"', feedback)
        self.assertIn("se.cfg_kanban_cycle=%s or se.work_order=%s", feedback)
        self.assertIn('work_order.status != "Completed"', feedback)
        self.assertIn('"status": ["!=", "Completed"]', feedback)
        self.assertIn('evaluate_gate(cycle.name, "Before Cycle Close")', feedback)
        self.assertIn('event_type="Physical Production Cycle Completed"', feedback)
        self.assertIn('event_type="Physical Production Card Recycled"', feedback)
        self.assertIn('card.db_set("active_cycle", None', feedback)
        self.assertIn("def _complete_related_operation_cycles(owner_cycle):", feedback)
        self.assertIn("def _related_operation_close_context(", feedback)
        self.assertIn("Related Operation Cycle Auto-Completed", feedback)
        self.assertIn("Related Operation Card Auto-Released", feedback)
        self.assertIn("Related operation Card cycle(s) are not ready", feedback)
        self.assertIn('result["related_operation_cycles"] = related', feedback)
        self.assertIn("reconcile_physical_production_cycle(card.active_cycle)", operator_api)
        self.assertIn('"production_reconciliation": production_reconciliation', operator_api)
        self.assertIn("Production card is waiting to recycle", operator_panel)
        self.assertIn("Related operation Cards automatically closed and released", operator_panel)

    def test_same_company_tagged_warehouse_transfer_is_guided_by_erp_stock_entry(self):
        service = (APP_ROOT / "services" / "production_trace.py").read_text()
        stock_entry_form = (APP_ROOT / "public" / "js" / "stock_entry.js").read_text()
        logistics_api = (APP_ROOT / "api" / "logistics.py").read_text()
        logistics_panel = (APP_ROOT / "cfg_kanban" / "page" / "kanban_logistics" /
                           "kanban_logistics.js").read_text()
        install = (APP_ROOT / "install.py").read_text()
        self.assertIn('"Material Transfer",', service)
        self.assertIn('return _purpose(doc) in ("Material Transfer",', service)
        self.assertIn('"Material Transfer",', stock_entry_form)
        self.assertIn("INTERNAL_TRANSFER_RESPONSIBILITY", logistics_api)
        self.assertIn("def _internal_transfer_summaries(", logistics_api)
        self.assertIn('"internal_transfers": _internal_transfer_summaries(profile)', logistics_api)
        self.assertIn("Manual Material Transfer Fallback", logistics_panel)
        self.assertIn("Tagged Warehouse Transfer", logistics_panel)
        self.assertIn("Internal Warehouse Transfer", install)

    def test_handling_unit_replacement_print_encodes_visible_code(self):
        path = (APP_ROOT / "cfg_kanban" / "print_format" /
                "cfg_kanban_handling_unit_tag" / "cfg_kanban_handling_unit_tag.json")
        print_format = json.loads(path.read_text())
        html = print_format["html"]
        self.assertIn("get_qr_svg(doc.handling_unit_id", html)
        self.assertIn("get_code128_svg(doc.handling_unit_id", html)
        self.assertNotIn("get_qr_svg(doc.opaque_token", html)

    def test_handling_unit_offers_fixed_bin_slot_label_sizes(self):
        expected_formats = {
            "cfg_kanban_bin_slot_label_50x30": ("50mm 30mm", False),
            "cfg_kanban_bin_slot_label_100x50": ("100mm 50mm", True),
            "cfg_kanban_bin_slot_card_a6": ("148mm 105mm", True),
        }
        for folder, (page_size, has_qr) in expected_formats.items():
            path = (APP_ROOT / "cfg_kanban" / "print_format" / folder /
                    f"{folder}.json")
            print_format = json.loads(path.read_text())
            self.assertEqual(print_format["doc_type"], "CFG Kanban Handling Unit")
            self.assertIn(page_size, print_format["css"])
            self.assertIn("get_code128_svg(doc.handling_unit_id", print_format["html"])
            self.assertNotIn("doc.current_qty", print_format["html"])
            self.assertEqual(
                "get_qr_svg(doc.handling_unit_id" in print_format["html"],
                has_qr,
            )

        form_script = (APP_ROOT / "public" / "js" /
                       "cfg_kanban_handling_unit.js").read_text()
        self.assertIn('__("Print Labels")', form_script)
        self.assertIn('"CFG Kanban Bin Slot Label 50x30"', form_script)
        self.assertIn('"CFG Kanban Bin Slot Label 100x50"', form_script)
        self.assertIn('"CFG Kanban Bin Slot Card A6"', form_script)

    def test_handling_unit_scan_api_uses_central_physical_resolver(self):
        scan_source = (APP_ROOT / "api" / "scan.py").read_text()
        self.assertIn("resolve_logistics_scan(token)", scan_source)
        self.assertNotIn(
            '"CFG Kanban Handling Unit", {"opaque_token": token}', scan_source
        )

    def test_legacy_blank_handling_unit_has_controlled_warehouse_recovery(self):
        api = (APP_ROOT / "api" / "logistics.py").read_text()
        form = (APP_ROOT / "public" / "js" /
                "cfg_kanban_handling_unit.js").read_text()
        self.assertIn("def assign_initial_warehouse(", api)
        self.assertIn("validate_warehouse_company(warehouse, unit.inventory_company", api)
        self.assertIn("_assert_erp_stock(unit, warehouse, unit.current_qty)", api)
        self.assertIn('event_type="Location Transfer"', api)
        self.assertIn("Assign Initial Warehouse", form)

    def test_tag_range_lookup_is_lazy_and_materialization_is_controlled(self):
        resolver = (APP_ROOT / "services" / "logistics_foundation.py").read_text()
        registry = (APP_ROOT / "services" / "tag_registry.py").read_text()
        handling = (ROOT / "cfg_kanban_handling_unit" /
                    "cfg_kanban_handling_unit.py").read_text()
        form = (APP_ROOT / "public" / "js" /
                "cfg_kanban_handling_unit.js").read_text()
        self.assertIn("resolve_tag_range_candidate(code)", resolver)
        self.assertIn('"identity_type": "Tag Range Candidate"', registry)
        self.assertIn("for update", registry.lower())
        self.assertIn("materialize_tag_family_for_code", handling)
        self.assertIn('identity.identity_type === "Tag Range Candidate"', form)
        receiving = (APP_ROOT / "api" / "receiving.py").read_text()
        production = (APP_ROOT / "services" / "production_trace.py").read_text()
        for source in (receiving, production):
            self.assertIn(
                'identity.get("identity_type") == "Registered Tag Identity"', source
            )

    def test_intercompany_manifest_schema_and_commands_are_present(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        self.assertTrue({"CFG Kanban Movement Manifest",
                         "CFG Kanban Manifest Line"}.issubset(schemas))
        manifest = {row["fieldname"]: row for row in
                    schemas["CFG Kanban Movement Manifest"]["fields"]}
        self.assertEqual(manifest["lines"]["options"], "CFG Kanban Manifest Line")
        self.assertTrue({"logistics_route", "state", "source_company",
                         "source_warehouse", "destination_company",
                         "destination_warehouse", "internal_customer",
                         "internal_supplier", "dispatch_delivery_note",
                         "receipt_purchase_receipt", "preparation_key",
                         "dispatch_key", "receipt_key"}.issubset(manifest))
        self.assertEqual(schemas["CFG Kanban Manifest Line"].get("istable"), 1)

        commands = next(row for row in schemas["CFG ERP Command"]["fields"]
                        if row["fieldname"] == "command_type")["options"].splitlines()
        self.assertIn("Create Intercompany Delivery Note", commands)
        self.assertIn("Create Intercompany Purchase Receipt", commands)
        command_fields = {row["fieldname"]: row for row in
                          schemas["CFG ERP Command"]["fields"]}
        self.assertEqual(command_fields["command_type"].get("reqd"), 1)
        self.assertFalse(command_fields["kanban_cycle"].get("reqd", 0))

    def test_internal_transfer_kanban_uses_controlled_stock_entries(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        route = {row["fieldname"]: row for row in
                 schemas["CFG Kanban Logistics Route"]["fields"]}
        self.assertIn("Internal Warehouse Transfer", route["route_type"]["options"])
        self.assertEqual(
            route["internal_transfer_mode"]["options"].splitlines(),
            ["Direct Transfer", "Goods in Transit"],
        )
        master = {row["fieldname"]: row for row in schemas["CFG Kanban Master"]["fields"]}
        self.assertEqual(master["logistics_route"]["options"], "CFG Kanban Logistics Route")
        manifest = {row["fieldname"]: row for row in
                    schemas["CFG Kanban Movement Manifest"]["fields"]}
        self.assertTrue({
            "manifest_type", "kanban_cycle", "source_signal", "internal_transfer_mode",
            "dispatch_stock_entry", "receipt_stock_entry", "auto_submit_internal_dispatch",
            "auto_submit_internal_receipt",
        }.issubset(manifest))
        line = {row["fieldname"]: row for row in
                schemas["CFG Kanban Manifest Line"]["fields"]}
        self.assertEqual(
            line["line_kind"]["options"].splitlines(),
            ["Tagged Stock", "ERP Stock without Physical Tag"],
        )
        commands = next(row for row in schemas["CFG ERP Command"]["fields"]
                        if row["fieldname"] == "command_type")["options"].splitlines()
        self.assertIn("Create Internal Transfer Dispatch", commands)
        self.assertIn("Create Internal Transfer Receipt", commands)

        gateway = (APP_ROOT / "integrations" / "erp_gateway.py").read_text()
        feedback = (APP_ROOT / "integrations" / "logistics_feedback.py").read_text()
        logistics = (APP_ROOT / "api" / "logistics.py").read_text()
        triggers = (APP_ROOT / "services" / "triggers.py").read_text()
        self.assertIn('stock_entry_type": "Material Transfer"', gateway)
        self.assertIn('"add_to_transit": 1 if stage == "Outward" else 0', gateway)
        self.assertIn('"outgoing_stock_entry"', gateway)
        self.assertIn("def validate_internal_stock_entry", feedback)
        self.assertIn("def on_internal_stock_entry_submit", feedback)
        self.assertIn('{"Outward", "Receipt"}', feedback)
        self.assertIn("def create_transfer_manifest", (APP_ROOT / "services" /
                                                        "internal_transfer.py").read_text())
        self.assertIn('master.control_type == "Transfer"', triggers)
        self.assertIn("ERP Stock without Physical Tag", logistics)
        self.assertIn("def trigger_transfer_card", logistics)
        self.assertIn("def _receipt_retry_available", logistics)
        self.assertIn("def _transfer_tag_policy", logistics)
        self.assertIn("A physical Stock Tag must move in full", logistics)
        self.assertIn("can_scan_dispatch_tags", logistics)
        self.assertIn('frappe.get_meta(doctype).has_field("status")', logistics)
        self.assertIn('1: "Submitted"', logistics)

        panel = (APP_ROOT / "cfg_kanban" / "page" / "kanban_logistics" /
                 "kanban_logistics.js").read_text()
        self.assertIn("Warehouse Transfer Tags", panel)
        self.assertIn("m.can_scan_dispatch_tags !== false", panel)

    def test_customer_delivery_session_foundation_is_company_scoped(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        self.assertTrue({"CFG Kanban Delivery Session", "CFG Kanban Delivery Allocation",
                         "CFG Kanban Delivery Proof"}.issubset(schemas))

        session = {row["fieldname"]: row for row in
                   schemas["CFG Kanban Delivery Session"]["fields"]}
        self.assertTrue({
            "state", "customer_scan_point", "site_code", "site_name",
            "selling_company", "customer", "customer_address", "source_warehouse",
            "vehicle_reference", "price_list", "auto_submit_delivery_note",
            "proof_policy", "operator_session", "started_by_operator", "idempotency_key",
            "delivery_note", "delivery_command", "delivery_key", "delivery_revision",
            "delivery_confirmed_by", "delivery_operator_session", "exception",
            "delivery_proof", "proof_disposition", "proof_submitted_on",
        }.issubset(session))
        self.assertEqual(session["idempotency_key"].get("unique"), 1)

        allocation = {row["fieldname"]: row for row in
                      schemas["CFG Kanban Delivery Allocation"]["fields"]}
        self.assertTrue({
            "delivery_session", "handling_unit", "visible_code", "item_code",
            "batch_no", "stock_uom", "allocated_qty", "delivered_qty",
            "source_warehouse", "reservation_key", "active_handling_unit_key",
            "movement_state_before_reservation", "reservation_ledger",
            "release_ledger", "release_key",
        }.issubset(allocation))
        self.assertEqual(allocation["reservation_key"].get("unique"), 1)
        self.assertEqual(allocation["active_handling_unit_key"].get("unique"), 1)
        self.assertEqual(allocation["release_key"].get("unique"), 1)

        proof = {row["fieldname"]: row for row in
                 schemas["CFG Kanban Delivery Proof"]["fields"]}
        self.assertTrue({
            "delivery_session", "delivery_note", "proof_policy", "disposition",
            "recipient_name", "unattended_reason", "location_captured",
            "latitude", "longitude",
            "photo_count", "signature_count", "attachment_count", "submitted_on",
            "submitted_by_operator", "idempotency_key", "media_evidence_html",
        }.issubset(proof))
        self.assertEqual(proof["delivery_session"].get("unique"), 1)
        self.assertEqual(proof["idempotency_key"].get("unique"), 1)
        self.assertEqual(proof["location_captured"]["fieldtype"], "Check")

        delivery_proof_service = (
            APP_ROOT / "services" / "delivery_proof.py"
        ).read_text()
        self.assertIn("return 0, 0, False", delivery_proof_service)
        self.assertIn('"location_captured": 1 if location_captured else 0',
                      delivery_proof_service)

        command = {row["fieldname"]: row for row in
                   schemas["CFG ERP Command"]["fields"]}
        self.assertEqual(command["delivery_session"]["options"],
                         "CFG Kanban Delivery Session")
        command_types = command["command_type"]["options"].splitlines()
        self.assertIn("Create Customer Delivery Note", command_types)
        self.assertNotIn("Create Customer Sales Invoice", command_types)

        for doctype in ("CFG Kanban Event", "CFG Kanban Exception"):
            fields = {row["fieldname"]: row for row in schemas[doctype]["fields"]}
            self.assertEqual(fields["delivery_session"]["options"],
                             "CFG Kanban Delivery Session")

        install = (APP_ROOT / "install.py").read_text()
        service = (APP_ROOT / "services" / "customer_delivery.py").read_text()
        panel = (APP_ROOT / "cfg_kanban" / "page" / "kanban_logistics" /
                 "kanban_logistics.js").read_text()
        self.assertIn('"cfg_is_vehicle_warehouse"', install)
        self.assertIn('"cfg_vehicle_reference"', install)
        self.assertIn('"Customer Delivery"', install)
        self.assertIn("def start_delivery_session", service)
        self.assertIn("def cancel_delivery_session", service)
        self.assertIn("def allocate_delivery_stock", service)
        self.assertIn("def confirm_delivery_allocations", service)
        self.assertIn("def release_delivery_allocation", service)
        self.assertIn("def get_customer_delivery_requirements", service)
        self.assertIn("def create_customer_delivery_document", service)
        self.assertIn('event_type="Reserve"', service)
        self.assertIn('event_type="Unreserve"', service)
        self.assertIn("state.lookup.customer_site", panel)
        self.assertIn("Lock Customer and Vehicle", panel)
        self.assertIn("Start Allocation Scanning", panel)
        self.assertIn("Confirm Customer Allocation", panel)
        self.assertIn("Create Delivery Note", panel)
        self.assertIn("Customer Delivery Note Details", panel)
        self.assertIn("Capture / Close Delivery", panel)
        self.assertIn("Submit Proof and Close", panel)

        proof_service = (APP_ROOT / "services" / "delivery_proof.py").read_text()
        self.assertIn("def get_or_create_delivery_proof", proof_service)
        self.assertIn("def submit_delivery_proof", proof_service)
        self.assertIn('"Unattended Delivery Allowed"', proof_service)

        container_service = (APP_ROOT / "services" / "container_contents.py").read_text()
        genealogy = (APP_ROOT / "services" / "genealogy.py").read_text()
        genealogy_panel = (APP_ROOT / "cfg_kanban" / "page" / "material_genealogy" /
                           "material_genealogy.js").read_text()
        self.assertIn("def assert_container_not_in_open_delivery", container_service)
        self.assertIn('delivery_allocations=self.deliveries()', (APP_ROOT / 'services' / 'genealogy_evidence.py').read_text())
        self.assertIn("Customer Delivery Allocation History", (APP_ROOT / "services" / "genealogy_printing.py").read_text())

        gateway = (APP_ROOT / "integrations" / "erp_gateway.py").read_text()
        feedback = (APP_ROOT / "integrations" / "logistics_feedback.py").read_text()
        self.assertIn('@handler("Create Customer Delivery Note")', gateway)
        self.assertIn("def build_customer_delivery_note", gateway)
        self.assertIn("_on_customer_delivery_submit", feedback)
        self.assertIn("_on_customer_delivery_cancel", feedback)
        self.assertIn('event_type="Deliver"', feedback)
        self.assertIn('event_type="Customer Return"', feedback)

    def test_intercompany_erp_feedback_and_trace_fields_are_registered(self):
        hooks = (APP_ROOT / "hooks.py").read_text()
        install = (APP_ROOT / "install.py").read_text()
        gateway = (APP_ROOT / "integrations" / "erp_gateway.py").read_text()
        logistics = (APP_ROOT / "api" / "logistics.py").read_text()
        page_root = APP_ROOT / "cfg_kanban" / "page"
        logistics_panel = (page_root / "kanban_logistics" / "kanban_logistics.js").read_text()
        operator_panel = (page_root / "kanban_operator" / "kanban_operator.js").read_text()
        task_panel = (page_root / "kanban_tasks" / "kanban_tasks.js").read_text()
        self.assertIn('"Delivery Note": {', hooks)
        self.assertIn("on_delivery_note_submit", hooks)
        self.assertIn('"cfg_movement_manifest"', install)
        self.assertIn('@handler("Create Intercompany Delivery Note")', gateway)
        self.assertIn('@handler("Create Intercompany Purchase Receipt")', gateway)
        self.assertIn("build_intercompany_delivery_note", gateway)
        self.assertIn('"inter_company_reference": payload["counterpart_document"]', gateway)
        self.assertIn('"delivery_note_item": delivery_note_item', gateway)
        self.assertIn("get_required_erp_inputs", gateway)
        self.assertIn("apply_required_erp_inputs", gateway)
        self.assertIn("Sales Team allocated percentage must total 100%", gateway)
        self.assertIn("resolve_logistics_scan(scan_value)", logistics)
        self.assertIn("Receiving operator must scan every Manifest tag", logistics)
        self.assertIn("def get_dispatch_requirements", logistics)
        self.assertIn("def lookup_logistics_tag", logistics)
        self.assertIn('"recent_manifests"', logistics)
        self.assertIn("_dispatch_retry_available", logistics)
        self.assertIn('route["can_dispatch"]', logistics)
        self.assertIn('("Supervisor", "Development Proxy")', logistics)
        self.assertIn('scan_mode: "lookup"', logistics_panel)
        self.assertIn("Start Dispatch Scanning", logistics_panel)
        self.assertIn("Recently Completed", logistics_panel)
        self.assertIn("Done — Clear Screen", logistics_panel)
        self.assertIn("Scan / Change Operator", logistics_panel)
        self.assertIn("cfg-logistics-compact-identity", logistics_panel)
        self.assertIn("install_compact_identity_scroll", logistics_panel)
        self.assertIn("update_compact_identity_visibility", logistics_panel)
        self.assertIn("cfg-logistics-session-actions", logistics_panel)
        self.assertIn("options?.restore && TERMINAL_STATES.has", logistics_panel)
        self.assertIn("def remove_dispatch_tag", logistics)
        self.assertIn("Manifest Dispatch Selection Removed", logistics)
        self.assertIn("line_name=None", logistics)
        self.assertIn('frappe.set_route("kanban-logistics")', operator_panel)
        self.assertIn('frappe.set_route("kanban-logistics")', task_panel)
        for panel in (logistics_panel, operator_panel, task_panel):
            self.assertIn("sync_session_from_storage", panel)
            self.assertIn("stored_token ===", panel)
        self.assertIn("Refresh Operator Session", operator_panel)
        self.assertIn("get_card_live_revision", operator_panel)
        self.assertIn("check_live_updates", operator_panel)
        self.assertIn("initial_sync: true", operator_panel)
        self.assertIn("const context_changed = JSON.stringify", operator_panel)
        self.assertIn("announce_change", operator_panel)
        self.assertIn("Go to current work", operator_panel)
        self.assertIn("scrollIntoView", operator_panel)
        self.assertIn("preventScroll: true", operator_panel)
        self.assertIn("function material_entry_live_action", operator_panel)
        self.assertIn("function process_task_next_instruction", operator_panel)
        self.assertIn('data-live-focus="material-job:', operator_panel)
        self.assertIn('data-live-focus="stock-entry:', operator_panel)
        self.assertIn('title: __("Supervisor ERP attention")', operator_panel)
        self.assertIn("Overall route progress", operator_panel)

        operator_api = (APP_ROOT / "api" / "operator.py").read_text()
        self.assertIn("def get_card_live_revision", operator_api)
        self.assertIn('hashlib.sha256', operator_api)
        self.assertIn('"CFG Kanban Process Execution"', operator_api)
        self.assertIn("def _production_progress", operator_api)

        feedback = (APP_ROOT / "integrations" / "erp_feedback.py").read_text()
        self.assertIn("def _release_mirrored_job_card_progress", feedback)
        self.assertIn("def reconcile_cycle_job_card_progress", feedback)
        self.assertIn("if not execution_doc.runtime_allocation", feedback)
        self.assertIn("releasable_increment", feedback)
        self.assertIn("reconcile_cycle_job_card_progress(cycle.name)", operator_api)

        card_controller = (APP_ROOT / "cfg_kanban" / "doctype" / "cfg_kanban_card" /
                           "cfg_kanban_card.py").read_text()
        card_form = (APP_ROOT / "public" / "js" / "cfg_kanban_card.js").read_text()
        self.assertIn("Permanent identity cards cannot use a Kanban Master", card_controller)
        self.assertIn('("Purchase Replenishment", "Transfer", "Withdrawal")', card_controller)
        self.assertIn("Task Schedule is not required", card_form)

    def test_card_and_cycle_capture_company_snapshot(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        for doctype in ("CFG Kanban Card", "CFG Kanban Cycle"):
            company = next(row for row in schemas[doctype]["fields"]
                           if row["fieldname"] == "company")
            self.assertEqual(company["options"], "Company")
            self.assertEqual(company.get("read_only"), 1)

    def test_permanent_workstation_and_warehouse_access_cards_are_wired(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        card_fields = {
            row["fieldname"]: row for row in schemas["CFG Kanban Card"]["fields"]
        }
        card_types = card_fields["card_type"]["options"].splitlines()
        purposes = card_fields["location_purpose"]["options"].splitlines()
        behaviours = card_fields["card_behavior"]["options"].splitlines()
        self.assertIn("Workstation Queue Card", card_types)
        self.assertIn("Warehouse Operations", purposes)
        self.assertIn("WORKSTATION_QUEUE_CARD", behaviours)
        self.assertEqual(card_fields["queue_company"]["options"], "Company")
        self.assertEqual(card_fields["current_station"]["options"], "Workstation")

        controller = (APP_ROOT / "cfg_kanban" / "doctype" / "cfg_kanban_card" /
                      "cfg_kanban_card.py").read_text()
        operator = (APP_ROOT / "api" / "operator.py").read_text()
        logistics = (APP_ROOT / "api" / "logistics.py").read_text()
        scan = (APP_ROOT / "api" / "scan.py").read_text()
        card_form = (APP_ROOT / "public" / "js" / "cfg_kanban_card.js").read_text()
        operator_panel = (APP_ROOT / "cfg_kanban" / "page" / "kanban_operator" /
                          "kanban_operator.js").read_text()
        logistics_panel = (APP_ROOT / "cfg_kanban" / "page" / "kanban_logistics" /
                           "kanban_logistics.js").read_text()
        self.assertIn("Queue Company is required", controller)
        self.assertIn("def _workstation_queue_context", operator)
        self.assertIn("allowed_operations", operator)
        self.assertIn("def get_warehouse_operations_context", logistics)
        self.assertIn("def _resolve_kanban_card_scan", logistics)
        self.assertIn('(\"qr_code\", \"uuid\", \"card_number\", \"name\")', logistics)
        self.assertIn("_authorized_route_names(profile)", logistics)
        self.assertIn('"Workstation Queue Card"', scan)
        self.assertIn("Permanent access cards do not create production Cycles", scan)
        self.assertIn("CFG Workstation Queue Card", card_form)
        self.assertIn("CFG Warehouse Operations Card", card_form)
        self.assertIn("render_workstation_queue", operator_panel)
        self.assertIn("render_warehouse_operations", logistics_panel)
        self.assertIn("server_error_message", logistics_panel)
        self.assertIn("state_colour(row.state)", logistics_panel)
        self.assertIn("state_colour(row.current_state)", logistics_panel)
        self.assertNotIn("${indicator(row.", logistics_panel)

        for print_format in (
            "cfg_workstation_queue_card/cfg_workstation_queue_card.json",
            "cfg_warehouse_operations_card/cfg_warehouse_operations_card.json",
        ):
            self.assertTrue((APP_ROOT / "cfg_kanban" / "print_format" / print_format).exists())

    def test_dispatch_e1_profile_launcher_is_policy_only_and_scanner_accessible(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        profile = schemas["CFG Kanban Dispatch Profile"]
        fields = {row["fieldname"]: row for row in profile["fields"]}
        self.assertTrue({
            "profile_name", "business_label", "dispatch_point", "company",
            "source_warehouse", "plan_type", "fulfilment_mode",
            "destination_assignment_policy", "tag_policy", "stock_rotation_policy",
            "approval_required", "dispatch_responsibility", "revision",
        }.issubset(fields))
        self.assertEqual(fields["plan_type"]["options"], "Customer Order\nOpen Route Stock")
        self.assertIn("Goods in Transit", fields["fulfilment_mode"]["options"])
        responsibility_permissions = {
            row["role"]: row for row in schemas["CFG Kanban Responsibility"]["permissions"]
        }
        self.assertEqual(responsibility_permissions["Stock Manager"]["read"], 1)
        self.assertEqual(
            responsibility_permissions["CFG Kanban System Maintenance"]["write"], 1
        )

        card_fields = {
            row["fieldname"]: row for row in schemas["CFG Kanban Card"]["fields"]
        }
        self.assertIn("Dispatch Operations", card_fields["location_purpose"]["options"])
        card_controller = (APP_ROOT / "cfg_kanban" / "doctype" / "cfg_kanban_card" /
                           "cfg_kanban_card.py").read_text()
        card_form = (APP_ROOT / "public" / "js" / "cfg_kanban_card.js").read_text()
        profile_controller = (ROOT / "cfg_kanban_dispatch_profile" /
                              "cfg_kanban_dispatch_profile.py").read_text()
        logistics = (APP_ROOT / "api" / "logistics.py").read_text()
        panel = (APP_ROOT / "cfg_kanban" / "page" / "kanban_logistics" /
                 "kanban_logistics.js").read_text()
        self.assertIn('"Dispatch Operations"', card_controller)
        self.assertIn("CFG Dispatch Operations Card", card_form)
        self.assertIn("def get_dispatch_operations_context", logistics)
        self.assertIn('result["dispatch_operations"]', logistics)
        self.assertIn("_responsibilities(profile)", logistics)
        self.assertIn("render_dispatch_operations", panel)
        self.assertIn("render_dispatch_operations", panel)
        self.assertIn("Profile policy used by every new Dispatch Plan", panel)
        self.assertIn("Prepare and fulfil customer stock", panel)
        self.assertIn("dialog.onhide = focus_scanner", panel)
        self.assertIn("Source Warehouse must match Dispatch Operations Card", profile_controller)
        self.assertIn("Select at Receipt is valid only for Goods in Transit", profile_controller)

        print_format = (APP_ROOT / "cfg_kanban" / "print_format" /
                        "cfg_dispatch_operations_card" /
                        "cfg_dispatch_operations_card.json")
        self.assertTrue(print_format.exists())
        printed = json.loads(print_format.read_text())
        self.assertEqual(printed["doc_type"], "CFG Kanban Card")
        self.assertIn("Profile selection does not move stock", printed["html"])

        workspace_path = (APP_ROOT / "cfg_kanban" / "workspace" /
                          "cfg_dispatch_control" / "cfg_dispatch_control.json")
        workspace = json.loads(workspace_path.read_text())
        self.assertEqual(workspace["parent_page"], "CFG Kanban")
        shortcuts = {row["label"]: row["link_to"] for row in workspace["shortcuts"]}
        self.assertEqual(shortcuts["Logistics Operator Panel"], "kanban-logistics")
        self.assertEqual(shortcuts["Dispatch Profiles"], "CFG Kanban Dispatch Profile")

    def test_dispatch_e2_plan_reservation_is_audited_without_stock_movement(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        plan = schemas["CFG Kanban Dispatch Plan"]
        plan_fields = {row["fieldname"]: row for row in plan["fields"]}
        self.assertTrue({
            "state", "dispatch_profile", "profile_revision", "profile_snapshot_json",
            "profile_snapshot_hash", "dispatch_point", "company", "source_warehouse",
            "plan_type", "tag_policy", "customer_site", "logistics_route", "lines",
            "total_requested_qty", "total_reserved_qty", "idempotency_key",
        }.issubset(plan_fields))
        self.assertEqual(
            plan_fields["state"]["options"],
            "Draft\nAwaiting Approval\nApproved\nPicking\nReady for Vehicle\nReady for Fulfilment\nFulfilment In Progress\nFulfilled\nVehicle Claimed\nLoading\nReady to Dispatch\nDispatch Pending\nLoaded\nReconciled\nCancelled\nException",
        )
        self.assertEqual(plan_fields["lines"]["options"], "CFG Kanban Dispatch Plan Line")

        allocation = schemas["CFG Kanban Dispatch Allocation"]
        allocation_fields = {row["fieldname"]: row for row in allocation["fields"]}
        self.assertTrue({
            "allocation_kind", "dispatch_plan", "dispatch_plan_line", "handling_unit",
            "allocated_qty", "reservation_ledger", "reservation_key",
            "active_handling_unit_key", "release_ledger", "release_key",
        }.issubset(allocation_fields))
        self.assertEqual(
            allocation_fields["allocation_kind"]["options"],
            "Tagged Stock\nUntagged ERP Stock",
        )
        self.assertEqual(allocation_fields["reservation_key"]["unique"], 1)
        self.assertEqual(allocation_fields["active_handling_unit_key"]["unique"], 1)

        service = (APP_ROOT / "services" / "dispatch_planning.py").read_text()
        allocation_controller = (ROOT / "cfg_kanban_dispatch_allocation" /
                                 "cfg_kanban_dispatch_allocation.py").read_text()
        logistics = (APP_ROOT / "api" / "logistics.py").read_text()
        panel = (APP_ROOT / "cfg_kanban" / "page" / "kanban_logistics" /
                 "kanban_logistics.js").read_text()
        self.assertIn("def create_dispatch_plan", service)
        self.assertIn("def approve_dispatch_plan", service)
        self.assertIn("def reserve_dispatch_tag", service)
        self.assertIn("def reserve_dispatch_untagged", service)
        self.assertIn("def release_dispatch_allocation", service)
        self.assertIn("def cancel_dispatch_plan", service)
        self.assertIn("def _suggested_tags", service)
        self.assertIn('result["suggested_tags_by_line"]', service)
        self.assertIn("assert_erp_stock(unit, plan.source_warehouse, requested)", service)
        self.assertIn("Dispatch Operations Card is inactive or blocked", service)
        self.assertIn('event_type="Reserve"', service)
        self.assertIn('event_type="Unreserve"', service)
        self.assertNotIn("Delivery Note", service)
        self.assertIn("Dispatch Plan Line does not belong", allocation_controller)
        self.assertIn("Untagged ERP stock Allocation cannot carry", allocation_controller)
        self.assertIn('"plans": dispatch_point_plans(card, profile)', logistics)
        self.assertIn('"CFG Kanban Dispatch Plan"', logistics)
        self.assertIn('"can_start": bool(profile.can_start)', logistics)
        self.assertIn("create_dispatch_plan_dialog", panel)
        self.assertIn("render_dispatch_plan", panel)
        self.assertIn("reserve_dispatch_plan_tag", panel)
        self.assertIn("Reserve Verified Untagged ERP Stock", panel)
        self.assertIn("Reservation does not move stock", panel)

        workspace = json.loads((APP_ROOT / "cfg_kanban" / "workspace" /
                                "cfg_dispatch_control" /
                                "cfg_dispatch_control.json").read_text())
        shortcuts = {row["label"]: row["link_to"] for row in workspace["shortcuts"]}
        self.assertEqual(shortcuts["Dispatch Plans"], "CFG Kanban Dispatch Plan")

    def test_dispatch_e3_vehicle_claim_loading_and_transfer_are_controlled(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        plan_fields = {
            row["fieldname"]: row
            for row in schemas["CFG Kanban Dispatch Plan"]["fields"]
        }
        self.assertTrue({
            "vehicle_warehouse", "vehicle_reference", "movement_manifest",
            "claim_key", "claimed_by_operator", "claimed_operator_session",
            "claimed_on", "loading_confirmed_on", "dispatch_started_on",
            "loaded_on", "total_loaded_qty",
        }.issubset(plan_fields))
        self.assertEqual(plan_fields["claim_key"]["unique"], 1)

        allocation_fields = {
            row["fieldname"]: row
            for row in schemas["CFG Kanban Dispatch Allocation"]["fields"]
        }
        self.assertTrue({
            "movement_manifest", "manifest_line", "load_confirmed",
            "loaded_by_operator", "loaded_operator_session", "loaded_on", "load_key",
        }.issubset(allocation_fields))
        self.assertEqual(allocation_fields["load_key"]["unique"], 1)

        manifest_fields = {
            row["fieldname"]: row
            for row in schemas["CFG Kanban Movement Manifest"]["fields"]
        }
        self.assertTrue({
            "dispatch_plan", "vehicle_warehouse", "vehicle_reference",
        }.issubset(manifest_fields))
        manifest_line_fields = {
            row["fieldname"]: row
            for row in schemas["CFG Kanban Manifest Line"]["fields"]
        }
        self.assertTrue({
            "dispatch_allocation", "loading_confirmed", "loading_confirmed_by",
            "loading_confirmed_on",
        }.issubset(manifest_line_fields))

        service = (APP_ROOT / "services" / "dispatch_planning.py").read_text()
        logistics = (APP_ROOT / "api" / "logistics.py").read_text()
        feedback = (APP_ROOT / "integrations" / "logistics_feedback.py").read_text()
        manifest_controller = (
            ROOT / "cfg_kanban_movement_manifest" / "cfg_kanban_movement_manifest.py"
        ).read_text()
        panel = (APP_ROOT / "cfg_kanban" / "page" / "kanban_logistics" /
                 "kanban_logistics.js").read_text()
        self.assertIn("def claim_dispatch_vehicle", service)
        self.assertIn("def confirm_plan_tag_loaded", service)
        self.assertIn("def confirm_dispatch_untagged_loaded", service)
        self.assertIn("def release_vehicle_claim", service)
        self.assertIn("def validate_plan_manifest_for_prepare", service)
        self.assertIn("for update", service)
        self.assertIn("partly reserved", service)
        self.assertIn("dispatch_plan_loading", logistics)
        self.assertIn("claimable_dispatch_plans", logistics)
        self.assertIn("mark_plan_dispatch_pending", logistics)
        self.assertIn("mark_plan_loaded", feedback)
        self.assertIn("_apply_dispatch_plan_vehicle_snapshot", manifest_controller)
        self.assertIn("Scan Lorry Card to Claim", panel)
        self.assertIn("Confirm Physical Pick", panel)
        self.assertIn("Confirm Loading / Prepare Dispatch", panel)
        self.assertIn("claim_dispatch_plan_vehicle", panel)

    def test_non_stock_operational_inventory_uses_tag_ledger_without_erp_stock_entry(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        manifest_fields = {
            row["fieldname"]: row
            for row in schemas["CFG Kanban Movement Manifest"]["fields"]
        }
        logistics = (APP_ROOT / "api" / "logistics.py").read_text()
        foundation = (APP_ROOT / "services" / "logistics_foundation.py").read_text()
        transfer = (APP_ROOT / "services" / "internal_transfer.py").read_text()
        withdrawal = (APP_ROOT / "services" / "withdrawal.py").read_text()
        master = (APP_ROOT / "cfg_kanban" / "doctype" / "cfg_kanban_master" /
                  "cfg_kanban_master.py").read_text()
        panel = (APP_ROOT / "cfg_kanban" / "page" / "kanban_logistics" /
                 "kanban_logistics.js").read_text()
        self.assertIn("def _is_non_stock_operational_manifest", logistics)
        self.assertIn("def _direct_manifest_inventory_mode_pending", logistics)
        self.assertIn("def _lock_manifest_inventory_control_mode", logistics)
        self.assertIn("def _confirm_non_stock_dispatch", logistics)
        self.assertIn("def _confirm_non_stock_receipt", logistics)
        self.assertIn('result["inventory_control_pending"]', logistics)
        self.assertIn("cannot mix ERP stock Items", logistics)
        self.assertIn("if manifest.kanban_cycle:", logistics)
        self.assertIn('return "Required Physical Tag"', logistics)
        self.assertEqual(
            manifest_fields["inventory_control_mode"]["options"],
            "\nERP Stock\nKanban Operational Inventory",
        )
        self.assertIn('"inventory_control_mode"', transfer)
        self.assertIn("ERPNext deliberately has no Bin/Stock Ledger balance", foundation)
        self.assertIn("maintains_stock and", transfer)
        self.assertIn("def _complete_non_stock_withdrawal", withdrawal)
        self.assertIn("NON_STOCK_TAG_POLICY", withdrawal)
        self.assertNotIn("Withdrawal control requires a stock Item", master)
        self.assertIn("Kanban operational inventory", panel)
        self.assertIn("Inventory mode awaiting first tag", panel)
        self.assertIn("Dispatch and receipt required", panel)
        self.assertIn("Confirm Tagged Withdrawal", panel)

    def test_operational_inventory_report_aggregates_tag_balances(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        report_root = (APP_ROOT / "cfg_kanban" / "report" /
                       "kanban_operational_inventory_balance")
        report = json.loads(
            (report_root / "kanban_operational_inventory_balance.json").read_text()
        )
        source = (report_root / "kanban_operational_inventory_balance.py").read_text()
        client = (report_root / "kanban_operational_inventory_balance.js").read_text()
        self.assertEqual(report["ref_doctype"], "CFG Kanban Handling Unit")
        self.assertEqual(report["report_type"], "Script Report")
        self.assertIn("sum(hu.current_qty) as total_qty", source)
        self.assertIn("sum(hu.reserved_qty) as reserved_qty", source)
        self.assertIn("sum(hu.available_qty) as available_qty", source)
        self.assertIn("group by hu.inventory_company, hu.current_warehouse", source)
        self.assertIn("def _tag_detail_data", source)
        self.assertIn("def _tag_detail_columns", source)
        self.assertIn("hu.identity_state = 'Active'", source)
        self.assertIn("end as container_tag_label", source)
        self.assertIn("end as physical_scan_code", source)
        self.assertIn("pc.name = hu.physical_container", source)
        self.assertIn('_("Audit Identity Code")', source)
        self.assertIn('default: "Kanban Operational Inventory"', client)
        self.assertIn('options: "Summary\\nTag Detail"', client)
        self.assertIn("data-cfg-inventory-tag-detail", client)
        self.assertIn('report.set_filter_value("display_mode", "Tag Detail")', client)
        handling_permissions = {
            row["role"]: row for row in schemas["CFG Kanban Handling Unit"]["permissions"]
        }
        for role in (
            "Manufacturing User", "Manufacturing Manager", "Stock User",
            "Stock Manager", "System Manager",
        ):
            self.assertEqual(handling_permissions[role].get("report"), 1)

    def test_dashboard_profile_supports_saved_multi_workstation_screens(self):
        profile_path = ROOT / "cfg_kanban_dashboard_profile" / "cfg_kanban_dashboard_profile.json"
        profile = json.loads(profile_path.read_text())
        fields = {row["fieldname"]: row for row in profile["fields"]}
        self.assertEqual(fields["workstations"]["options"], "CFG Kanban Dashboard Workstation")
        self.assertTrue({"view_type", "access_mode", "queue_depth", "refresh_interval_seconds",
                         "column_count", "company", "warehouse", "customer", "item_group"}
                        .issubset(fields))

    def test_dispatch_queue_and_sequence_audit_are_persistent(self):
        queue_path = ROOT / "cfg_kanban_dispatch_queue" / "cfg_kanban_dispatch_queue.json"
        queue = json.loads(queue_path.read_text())
        queue_fields = {row["fieldname"]: row for row in queue["fields"]}
        self.assertEqual(queue_fields["process_execution"].get("unique"), 1)
        self.assertTrue({"item_code", "target_qty", "workstation", "dispatch_status", "queue_position", "system_priority",
                         "supervisor_priority", "expedite", "sequence_source",
                         "last_sequence_change"}.issubset(queue_fields))

        audit_path = ROOT / "cfg_kanban_sequence_change" / "cfg_kanban_sequence_change.json"
        audit = json.loads(audit_path.read_text())
        audit_fields = {row["fieldname"] for row in audit["fields"]}
        self.assertTrue({"queue_entry", "process_execution", "workstation", "action",
                         "old_position", "new_position", "reason", "changed_by", "changed_on"}
                        .issubset(audit_fields))

    def test_controlled_interruption_fields_and_erp_commands_are_present(self):
        profile_path = ROOT / "cfg_kanban_operation_profile" / "cfg_kanban_operation_profile.json"
        profile_fields = {row["fieldname"] for row in json.loads(profile_path.read_text())["fields"]}
        self.assertTrue({"interruption_policy", "setup_family", "cleaning_class"}
                        .issubset(profile_fields))

        queue_path = ROOT / "cfg_kanban_dispatch_queue" / "cfg_kanban_dispatch_queue.json"
        queue_fields = {row["fieldname"] for row in json.loads(queue_path.read_text())["fields"]}
        self.assertTrue({"paused_for_queue_entry", "pause_reason", "wip_disposition",
                         "machine_condition", "expected_resume_on", "erp_timer_was_active",
                         "paused_by", "paused_on"}
                        .issubset(queue_fields))

        command_path = ROOT / "cfg_erp_command" / "cfg_erp_command.json"
        command = json.loads(command_path.read_text())
        options = next(row for row in command["fields"]
                       if row["fieldname"] == "command_type")["options"].splitlines()
        self.assertIn("Pause Job Card", options)
        self.assertIn("Resume Job Card", options)

    def test_operator_identity_and_audit_fields_use_employee(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        profile = schemas["CFG Kanban Operator Profile"]
        fields = {row["fieldname"]: row for row in profile["fields"]}
        self.assertEqual(fields["employee"]["options"], "Employee")
        self.assertTrue(fields["employee"]["unique"])
        self.assertEqual(fields["employee_name"]["fetch_from"],
                         "employee.employee_name")
        self.assertTrue(fields["employee_name"]["in_list_view"])
        self.assertTrue({"qr_token_hash", "pin_required", "pin", "kanban_role",
                         "can_start", "can_complete", "can_report_reject",
                         "can_partial_complete", "can_override", "can_reopen",
                         "responsibilities", "view_all_responsibilities",
                         "allowed_workstations", "allowed_operations"}.issubset(fields))
        self.assertEqual(fields["responsibilities"]["options"],
                         "CFG Kanban Operator Responsibility")
        self.assertEqual(fields["view_all_responsibilities"]["label"],
                         "View All Service Tasks")

        workstation = {row["fieldname"]: row for row in
                       schemas["CFG Kanban Allowed Workstation"]["fields"]}
        operation = {row["fieldname"]: row for row in
                     schemas["CFG Kanban Allowed Operation"]["fields"]}
        self.assertTrue(workstation["workstation"]["in_list_view"])
        self.assertTrue(operation["operation"]["in_list_view"])

    def test_service_responsibility_is_independent_from_erp_roles(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        schedule = {row["fieldname"]: row for row in
                    schemas["CFG Kanban Task Schedule"]["fields"]}
        task = {row["fieldname"]: row for row in schemas["CFG Kanban Task"]["fields"]}
        child = {row["fieldname"]: row for row in
                 schemas["CFG Kanban Operator Responsibility"]["fields"]}
        self.assertEqual(schedule["responsible_role"]["options"],
                         "CFG Kanban Responsibility")
        self.assertEqual(task["responsible_role"]["options"],
                         "CFG Kanban Responsibility")
        self.assertEqual(child["responsibility"]["options"],
                         "CFG Kanban Responsibility")

        progress = {row["fieldname"]: row for row in
                    schemas["CFG Kanban Operation Progress"]["fields"]}
        self.assertEqual(progress["operator"]["options"], "Employee")
        self.assertEqual(progress["terminal_user"]["options"], "User")
        self.assertEqual(progress["operator_session"]["options"],
                         "CFG Kanban Operator Session")

        event = {row["fieldname"]: row for row in schemas["CFG Kanban Event"]["fields"]}
        self.assertEqual(event["operator"]["options"], "Employee")
        self.assertEqual(event["user"]["options"], "User")

    def test_operator_session_is_separate_from_erp_login(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        fields = {row["fieldname"]: row for row in
                  schemas["CFG Kanban Operator Session"]["fields"]}
        self.assertEqual(fields["employee"]["options"], "Employee")
        self.assertEqual(fields["terminal_user"]["options"], "User")
        self.assertTrue(fields["session_token_hash"]["hidden"])
        self.assertTrue({"last_activity_on", "expires_on", "ended_on", "active",
                         "end_reason"}.issubset(fields))

    def test_process_task_profiles_are_part_of_master_configuration(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        master = {row["fieldname"]: row for row in schemas["CFG Kanban Master"]["fields"]}
        self.assertEqual(master["process_task_profiles"]["options"],
                         "CFG Kanban Process Task Profile")
        profile = {row["fieldname"]: row for row in
                   schemas["CFG Kanban Process Task Profile"]["fields"]}
        self.assertTrue({"task_key", "task_name", "task_type", "linked_operation",
                         "trigger_point", "mandatory", "blocking", "workstation", "asset",
                         "require_supervisor_verification", "validity_duration_hours",
                         "reuse_while_valid", "completion_rule"}.issubset(profile))
        self.assertTrue({"qc_controlled", "enable_sample_traveller", "test_method",
                         "specification_reference", "allow_conditional_release"}
                        .issubset(profile))

    def test_operation_configuration_is_visible_only_for_production_master(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        schema = schemas["CFG Kanban Master"]
        master = {row["fieldname"]: row for row in schema["fields"]}
        production_condition = "eval:doc.control_type=='Production'"
        self.assertEqual(master["production_control_section"]["fieldtype"],
                         "Section Break")
        self.assertEqual(master["production_control_section"]["depends_on"],
                         production_condition)
        for fieldname in ("operation_profiles", "process_task_profiles",
                          "operator_field_definitions"):
            self.assertEqual(master[fieldname]["depends_on"], production_condition)
        self.assertLess(schema["field_order"].index("rejected_warehouse"),
                        schema["field_order"].index("production_control_section"))
        self.assertLess(schema["field_order"].index("production_control_section"),
                        schema["field_order"].index("operation_profiles"))
        self.assertEqual(master["remarks_section"]["fieldtype"], "Section Break")
        self.assertNotIn("depends_on", master["remarks_section"])

    def test_process_task_runtime_is_auditable_and_filterable(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        task = {row["fieldname"]: row for row in
                schemas["CFG Kanban Process Task"]["fields"]}
        self.assertTrue({"kanban_cycle", "kanban_master", "task_key", "status",
                         "linked_process_execution", "assigned_employee", "started_by",
                         "completed_by", "execution_values", "verification_required",
                         "verified_by", "valid_until", "reused_from_task", "exception"}
                        .issubset(task))
        self.assertTrue({"item_code", "batch_no", "work_order", "process_qr_payload", "sample_id",
                         "sample_qr_payload", "qc_controlled", "qc_result",
                         "qc_disposition_notes", "qc_attempt", "qc_attempt_history",
                         "media_evidence_html"}.issubset(task))
        for fieldname in ("kanban_cycle", "task_name", "trigger_point", "status"):
            self.assertEqual(task[fieldname].get("in_list_view"), 1)
        event = {row["fieldname"]: row for row in schemas["CFG Kanban Event"]["fields"]}
        self.assertEqual(event["process_task"]["options"], "CFG Kanban Process Task")

    def test_dynamic_fields_support_operation_and_process_task_scopes(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        fields = {row["fieldname"]: row for row in
                  schemas["CFG Kanban Field Definition"]["fields"]}
        self.assertIn("Process Task", fields["definition_scope"]["options"].splitlines())
        self.assertIn("Verify", fields["capture_on"]["options"].splitlines())
        self.assertIn("process_task_key", fields)
        operator = {row["fieldname"] for row in
                    schemas["CFG Kanban Operator Profile"]["fields"]}
        self.assertIn("can_verify_tasks", operator)

    def test_standalone_task_domain_is_separate_from_production(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        schedule = {row["fieldname"]: row for row in
                    schemas["CFG Kanban Task Schedule"]["fields"]}
        self.assertTrue({"trigger_type", "interval_value", "next_due_on", "workstation",
                         "asset", "location", "task_field_definitions",
                         "require_supervisor_verification"}.issubset(schedule))
        self.assertTrue({"service_point_enabled", "service_point_code", "overlap_policy",
                         "holiday_policy", "holiday_list"}.issubset(schedule))
        self.assertEqual(schedule["overlap_policy"]["options"].splitlines(),
                         ["Prevent While Open", "Skipped While Open", "Allow Parallel Occurrences"])
        self.assertEqual(schedule["overlap_policy"]["default"], "Prevent While Open")
        self.assertEqual(schedule["task_field_definitions"]["options"],
                         "CFG Kanban Field Definition")
        task = {row["fieldname"]: row for row in schemas["CFG Kanban Task"]["fields"]}
        self.assertTrue({"task_schedule", "trigger_type", "generation_key", "status",
                         "requested_on", "due_on", "assigned_employee", "checklist_results",
                         "checklist_evidence", "execution_values", "verified_by",
                         "verification_status", "verification_notes", "exception"}.issubset(task))
        self.assertTrue({"supervisor_disposition", "disposition_by", "disposition_on",
                         "disposition_reason"}.issubset(task))
        self.assertTrue({"progress_count", "last_progress_by", "last_progress_on",
                         "last_progress_summary"}.issubset(task))
        self.assertEqual(task["checklist_evidence"]["options"],
                         "CFG Kanban Checklist Result")
        self.assertIn("Correction Required", task["status"]["options"].splitlines())
        self.assertTrue(task["work_order"].get("hidden"))
        self.assertTrue(task["job_card"].get("hidden"))

        evidence = {row["fieldname"]: row for row in
                    schemas["CFG Kanban Checklist Result"]["fields"]}
        self.assertTrue({"item_key", "item", "result", "captured_by", "captured_on"}
                        .issubset(evidence))

        execution_value = {row["fieldname"]: row for row in
                           schemas["CFG Kanban Execution Value"]["fields"]}
        self.assertTrue({"capture_on", "captured_by", "captured_on"}
                        .issubset(execution_value))

    def test_card_identity_supports_asset_location_and_task_behaviours(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        card = {row["fieldname"]: row for row in schemas["CFG Kanban Card"]["fields"]}
        options = card["card_type"]["options"].splitlines()
        self.assertTrue({"Asset Card", "Location Card", "Task Card"}.issubset(options))
        self.assertTrue({"card_behavior", "asset", "location_reference", "location_purpose",
                         "task_schedule"}
                        .issubset(card))
        self.assertFalse(card["kanban_master"].get("reqd", 0))

    def test_events_and_exceptions_link_both_task_domains(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        for doctype in ("CFG Kanban Event", "CFG Kanban Exception"):
            fields = {row["fieldname"]: row for row in schemas[doctype]["fields"]}
            self.assertEqual(fields["process_task"]["options"], "CFG Kanban Process Task")
            self.assertEqual(fields["standalone_task"]["options"], "CFG Kanban Task")

    def test_customer_return_workflows_separate_qc_custody_from_dn_correction(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        parent = {row["fieldname"]: row for row in
                  schemas["CFG Kanban Return Case"]["fields"]}
        self.assertTrue({
            "customer_scan_point", "original_delivery_session", "original_delivery_note",
            "delivery_proof", "selling_company", "customer", "site_code", "return_flow",
            "scan_token", "inspection_location", "correction_return_warehouse", "lines",
            "claimed_total_qty", "qc_operator", "qc_completed_on", "accounting_status",
            "accounting_source_basis", "correction_return_delivery_note", "idempotency_key",
            "customer_acknowledgement_name", "customer_acknowledged_on",
            "accounting_decided_by", "accounting_decided_on", "accounting_decision_notes",
            "credit_document_status", "accounting_revision",
            "disposition_status", "disposition_lines", "stock_disposition_entry",
            "stock_disposition_entry_status", "disposition_decided_by",
            "disposition_decided_on", "disposition_notes", "disposition_revision",
        }.issubset(parent))
        self.assertEqual(parent["lines"]["options"], "CFG Kanban Return Line")
        self.assertEqual(parent["disposition_lines"]["options"],
                         "CFG Kanban Return Disposition Line")
        self.assertTrue(parent["idempotency_key"].get("unique"))
        child = {row["fieldname"]: row for row in
                 schemas["CFG Kanban Return Line"]["fields"]}
        self.assertTrue({
            "original_delivery_allocation", "original_delivery_note_item", "original_handling_unit",
            "original_visible_code", "item_code", "batch_no", "expiry_date", "stock_uom",
            "delivered_qty", "claimed_qty", "received_qty", "accepted_qty",
            "rejected_qty", "condition", "qc_disposition", "qc_reason",
        }.issubset(child))
        event = {row["fieldname"]: row for row in schemas["CFG Kanban Event"]["fields"]}
        self.assertEqual(event["return_case"]["options"], "CFG Kanban Return Case")

        service = (APP_ROOT / "services" / "customer_returns.py").read_text()
        self.assertIn('"Customer Return for QC"', service)
        self.assertIn('"Delivery Note Correction"', service)
        self.assertIn("inspection custody", service.lower())
        self.assertNotIn("temporary_credit_note", service)
        self.assertIn("complete_qc_inspection", service)
        self.assertNotIn("bagos_changes", service)

        media_service = (APP_ROOT / "services" / "media.py").read_text()
        self.assertIn('"customer-return-evidence": {"CFG Kanban Return Case"}',
                      media_service)
        media_api = (APP_ROOT / "api" / "media.py").read_text()
        self.assertIn("create_return_case_upload_url", media_api)
        self.assertIn("archive_return_case_media", media_api)

        gateway = (APP_ROOT / "integrations" / "erp_gateway.py").read_text()
        self.assertIn('@handler("Create Correction Return Delivery Note")', gateway)
        self.assertIn('@handler("Create Customer Credit Return")', gateway)
        self.assertIn("make_return_doc", gateway)

        accounting = (APP_ROOT / "integrations" / "return_accounting_feedback.py").read_text()
        self.assertIn("Customer Credit Return Submitted", accounting)
        self.assertIn("must not update stock", accounting)
        hooks = (APP_ROOT / "hooks.py").read_text()
        self.assertIn('"CFG Kanban Return Case": "public/js/cfg_kanban_return_case.js"', hooks)
        self.assertIn('"Sales Invoice": {', hooks)
        self.assertIn("return_accounting_feedback.on_submit", hooks)
        self.assertIn("return_accounting_feedback.on_cancel", hooks)
        install = (APP_ROOT / "install.py").read_text()
        self.assertIn('"cfg_return_case"', install)
        self.assertIn('"cfg_return_disposition_line"', install)

        disposition = (APP_ROOT / "services" / "return_disposition.py").read_text()
        self.assertIn("Dispose Without Stock Receipt", disposition)
        self.assertIn("Create Customer Return Material Receipt", disposition)
        stock_feedback = (APP_ROOT / "integrations" / "return_stock_feedback.py").read_text()
        self.assertIn("Customer Return Stock Disposition Posted", stock_feedback)
        self.assertIn("Material Receipt quantity cannot differ", stock_feedback)
        self.assertIn('@handler("Create Customer Return Material Receipt")', gateway)

        disposition_child = {row["fieldname"]: row for row in
                             schemas["CFG Kanban Return Disposition Line"]["fields"]}
        self.assertTrue({
            "return_line", "item_code", "batch_no", "stock_uom", "qty", "disposition",
            "target_warehouse", "valuation_rate", "reason", "status", "stock_entry_detail",
        }.issubset(disposition_child))

    def test_l2_withdrawal_uses_controlled_material_issue(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        master = {row["fieldname"]: row for row in
                  schemas["CFG Kanban Master"]["fields"]}
        cycle = {row["fieldname"]: row for row in
                 schemas["CFG Kanban Cycle"]["fields"]}
        allocation = {row["fieldname"]: row for row in
                      schemas["CFG Kanban Withdrawal Allocation"]["fields"]}
        self.assertTrue({"withdrawal_reason", "auto_submit_withdrawal_stock_entry"}
                        .issubset(master))
        self.assertTrue({"withdrawal_status", "withdrawal_stock_entry",
                         "withdrawal_command", "withdrawal_tag_policy",
                         "withdrawal_allocations"}.issubset(cycle))
        self.assertEqual(cycle["withdrawal_allocations"]["options"],
                         "CFG Kanban Withdrawal Allocation")
        self.assertTrue({"line_kind", "handling_unit", "qty", "state",
                         "reserved_ledger", "consumed_ledger"}.issubset(allocation))

        gateway = (APP_ROOT / "integrations" / "erp_gateway.py").read_text()
        feedback = (APP_ROOT / "integrations" / "erp_feedback.py").read_text()
        trigger = (APP_ROOT / "services" / "triggers.py").read_text()
        service = (APP_ROOT / "services" / "withdrawal.py").read_text()
        logistics = (APP_ROOT / "api" / "logistics.py").read_text()
        panel = (APP_ROOT / "cfg_kanban" / "page" / "kanban_logistics" /
                 "kanban_logistics.js").read_text()
        install = (APP_ROOT / "install.py").read_text()
        self.assertIn('@handler("Create Kanban Stock Withdrawal")', gateway)
        self.assertIn('"stock_entry_type": "Material Issue"', gateway)
        self.assertIn("validate_withdrawal_stock_entry", feedback)
        self.assertIn('"Withdrawal": "Stock Withdrawal"', trigger)
        self.assertIn("get_default_naming_series", gateway)
        self.assertIn('doc.naming_series = get_default_naming_series(doc.doctype)', gateway)
        self.assertIn('["name", "docstatus"]', service)
        self.assertNotIn('["name", "status", "docstatus"]', service)
        self.assertIn("def prepare_withdrawal", service)
        self.assertIn("def complete_withdrawal", service)
        self.assertIn("def discard_withdrawal_draft", service)
        self.assertIn("def trigger_withdrawal_card", logistics)
        self.assertIn("render_withdrawal_card", panel)
        self.assertIn('"cfg_withdrawal_cycle"', install)
        self.assertIn('"cfg_withdrawal_allocation"', install)

    def test_existing_stock_adoption_is_audited_and_never_reports_production(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        adoption = {row["fieldname"]: row for row in
                    schemas["CFG Kanban Stock Adoption"]["fields"]}
        self.assertTrue({
            "status", "company", "warehouse", "item_code", "stock_uom", "batch_no",
            "adopted_qty", "visible_tag_code", "handling_unit", "erp_qty_at_adoption",
            "tagged_qty_before", "untagged_qty_before", "remaining_untagged_qty",
            "kanban_cycle", "cycle_allocated_qty", "adoption_reason",
            "adopted_by_operator", "operator_session", "adoption_key",
        }.issubset(adoption))
        self.assertTrue(adoption["adoption_key"].get("unique"))
        self.assertFalse(adoption["handling_unit"].get("reqd", 0))

        service = (APP_ROOT / "services" / "stock_adoption.py").read_text()
        panel = (APP_ROOT / "cfg_kanban" / "page" / "kanban_logistics" /
                 "kanban_logistics.js").read_text()
        report = (APP_ROOT / "cfg_kanban" / "report" /
                  "kanban_operational_inventory_balance" /
                  "kanban_operational_inventory_balance.py").read_text()
        install = (APP_ROOT / "install.py").read_text()
        self.assertIn("for update", service.lower())
        self.assertIn("active_tagged_qty", service)
        self.assertIn('event_type="Reserve"', service)
        self.assertIn('event_type="Unreserve"', service)
        self.assertNotIn("actual_good_qty", service)
        self.assertIn("Tag Existing ERP Stock", panel)
        self.assertIn("ERP Actual Stock", panel)
        self.assertIn("Quantity in this Container", panel)
        self.assertIn("preserve_quantity: true", panel)
        self.assertIn("Checking live ERP and tagged balances", panel)
        self.assertIn('dialog.get_field("kanban_cycle").refresh()', panel)
        self.assertNotIn('dialog.refresh_field("kanban_cycle")', panel)
        self.assertIn("untagged_erp_qty", report)
        self.assertIn('"Stock Adoption"', install)
        self.assertIn('"existing_stock_allocated_qty"', install)

    def test_production_material_flow_is_bom_mapped_and_operator_controlled(self):
        schemas = {schema["name"]: schema for _, schema in self._schemas()}
        master = {row["fieldname"]: row for row in
                  schemas["CFG Kanban Master"]["fields"]}
        rule = {row["fieldname"]: row for row in
                schemas["CFG Kanban Material Flow Rule"]["fields"]}
        command_options = next(
            row["options"] for row in schemas["CFG ERP Command"]["fields"]
            if row["fieldname"] == "command_type"
        )

        self.assertEqual(master["material_flow_rules"]["options"],
                         "CFG Kanban Material Flow Rule")
        self.assertIn("Transfer to WIP by Job Card",
                      master["production_material_mode"]["options"])
        self.assertIn("Skip WIP Transfer",
                      master["production_material_mode"]["options"])
        self.assertTrue({"item_code", "operation", "source_warehouse",
                         "bom_qty", "stock_uom", "wip_presentation_method",
                         "loose_wip_release_policy", "loose_wip_usage_timing",
                         "wip_bin_pool", "standard_bin_qty"}.issubset(rule))
        self.assertTrue(rule["item_code"].get("read_only"))
        self.assertTrue(rule["operation"].get("read_only"))
        self.assertIn("Create Production Material Transfer", command_options)
        self.assertIn("Create Production Material Consumption", command_options)
        self.assertIn("Create Production Manufacture Receipt", command_options)
        self.assertIn("Submit Production Stock Entry", command_options)

        handling_unit = {row["fieldname"]: row for row in
                         schemas["CFG Kanban Handling Unit"]["fields"]}
        pool = {row["fieldname"]: row for row in
                schemas["CFG Kanban WIP Bin Pool"]["fields"]}
        pool_entry = {row["fieldname"]: row for row in
                      schemas["CFG Kanban WIP Bin Pool Entry"]["fields"]}
        bin_capacity = {row["fieldname"]: row for row in
                        schemas["CFG Kanban WIP Bin Capacity"]["fields"]}
        load = {row["fieldname"]: row for row in
                schemas["CFG Kanban WIP Bin Load"]["fields"]}
        self.assertIn("Standard Quantity WIP Bin",
                      handling_unit["reusable_container_role"]["options"])
        self.assertIn("Loose Multi-Item WIP Bin",
                      handling_unit["reusable_container_role"]["options"])
        self.assertIn("Production Output Container",
                      handling_unit["reusable_container_role"]["options"])
        self.assertTrue(handling_unit["virtual_content"].get("hidden"))
        self.assertEqual(handling_unit["physical_container"]["options"],
                         "CFG Kanban Handling Unit")
        trace_line = {row["fieldname"]: row for row in
                      schemas["CFG Kanban Material Trace Line"]["fields"]}
        self.assertEqual(trace_line["physical_container"]["options"],
                         "CFG Kanban Handling Unit")
        self.assertEqual(
            handling_unit["wip_bin_capacities"]["options"],
            "CFG Kanban WIP Bin Capacity",
        )
        self.assertEqual(
            handling_unit["loose_wip_allowed_items"]["options"],
            "CFG Kanban Loose WIP Allowed Item",
        )
        loose_allowed_item = {row["fieldname"]: row for row in
                              schemas["CFG Kanban Loose WIP Allowed Item"]["fields"]}
        self.assertTrue({"item_code", "stock_uom", "active"}.issubset(
            loose_allowed_item
        ))
        self.assertTrue({"item_code", "full_bin_qty", "stock_uom", "active"}.issubset(
            bin_capacity
        ))
        self.assertTrue({
            "pool_name", "active", "pool_mode", "loose_consumption_policy",
            "company", "operation",
            "wip_warehouse", "require_bin_scan", "require_full_bin_consumption",
            "allow_supervisor_partial_exception", "bins",
        }.issubset(pool))
        self.assertEqual(pool["bins"]["options"], "CFG Kanban WIP Bin Pool Entry")
        self.assertTrue({"reusable_bin", "workstation", "priority", "active"}.issubset(pool_entry))
        self.assertIn("Standard Quantity Reusable WIP Bin",
                      rule["wip_presentation_method"]["options"])
        self.assertIn("Loose Multi-Item WIP Bin",
                      rule["wip_presentation_method"]["options"])
        self.assertIn("Every Operation Cycle",
                      rule["loose_wip_usage_timing"]["options"])
        self.assertIn("At Job Card End",
                      rule["loose_wip_usage_timing"]["options"])
        self.assertFalse(rule["standard_bin_qty"].get("mandatory_depends_on"))
        self.assertTrue({
            "status", "bin_mode", "reusable_bin", "wip_bin_pool", "company", "item_code",
            "batch_no", "standard_qty", "actual_qty", "stock_uom", "kanban_master",
            "kanban_cycle", "work_order", "job_card", "operation", "workstation",
            "source_warehouse", "wip_warehouse", "transfer_stock_entry",
            "consumption_stock_entry", "idempotency_key", "source_reservation_ledger",
            "source_confirmation_ledger", "source_reversal_ledger", "partial_exception",
            "exception_reason", "approved_by", "approved_by_operator",
            "exception_approved_on", "recovery_of_load", "recovery_reconciliation",
            "consumed_qty", "return_qty", "consumption_reason",
            "consumption_reported_by", "consumption_reported_on",
            "return_stock_entry", "return_stock_entry_detail",
            "return_confirmation_ledger", "returned_on",
        }.issubset(load))
        self.assertIn("Return Draft", load["status"]["options"])
        self.assertTrue(load["idempotency_key"].get("unique"))
        loose_usage = {row["fieldname"]: row for row in
                       schemas["CFG Kanban Loose WIP Usage"]["fields"]}
        self.assertTrue({
            "status", "reusable_bin", "wip_bin_load", "wip_bin_pool", "company",
            "item_code", "batch_no", "qty", "stock_uom", "kanban_master",
            "material_owner_cycle", "requesting_cycle", "work_order", "job_card",
            "process_execution", "operation", "workstation", "source_warehouse",
            "wip_warehouse", "consumption_stock_entry",
            "consumption_stock_entry_detail", "idempotency_key",
            "reported_by_operator", "operator_session", "reported_on", "posted_on",
            "reversal_reason", "notes",
        }.issubset(loose_usage))
        self.assertTrue(loose_usage["idempotency_key"].get("unique"))
        self.assertIn("Posting Reversed", loose_usage["status"]["options"])
        reconciliation = {row["fieldname"]: row for row in
                          schemas["CFG Kanban WIP Bin Reconciliation"]["fields"]}
        self.assertIn("Unused Return Cancellation",
                      reconciliation["reversal_context"]["options"])
        self.assertTrue({
            "status", "reversal_context", "decision", "wip_bin_load",
            "reusable_bin", "source_handling_unit", "company",
            "item_code", "batch_no", "qty", "stock_uom", "kanban_cycle",
            "work_order", "job_card", "operation", "workstation",
            "cancelled_stock_entry", "correction_stock_entry", "restored_load",
            "exception", "resolved_by_operator", "operator_session", "terminal_user",
            "reason", "resolution_notes", "previous_cycle_status",
            "previous_cycle_blocked", "previous_card_blocked",
            "previous_card_blocked_reason", "source_hold_ledger",
            "source_resolution_ledger",
        }.issubset(reconciliation))
        self.assertTrue(reconciliation["wip_bin_load"].get("unique"))

        loose_service = (APP_ROOT / "services" / "loose_wip.py").read_text()
        material_flow = (APP_ROOT / "services" /
                         "production_material_flow.py").read_text()
        operator_panel = (APP_ROOT / "cfg_kanban" / "page" /
                          "kanban_operator" / "kanban_operator.js").read_text()
        self.assertIn("def record_loose_usage", loose_service)
        self.assertIn("def bind_consolidated_consumption", loose_service)
        self.assertIn("Accumulate until Work Order close", loose_service)
        self.assertIn("def prepare_consolidated_loose_wip_consumption", material_flow)
        self.assertIn('"loose_wip_consolidated": 1', material_flow)
        self.assertIn("Record Loose WIP Use", operator_panel)
        self.assertIn("Prepare Consolidated Loose WIP Consumption", operator_panel)

        master_controller = (
            APP_ROOT / "cfg_kanban" / "doctype" / "cfg_kanban_master" /
            "cfg_kanban_master.py"
        ).read_text()
        service = (APP_ROOT / "services" / "production_material_flow.py").read_text()
        trace_service = (APP_ROOT / "services" / "production_trace.py").read_text()
        runtime_selector = (APP_ROOT / "services" / "runtime_selector.py").read_text()
        gateway = (APP_ROOT / "integrations" / "erp_gateway.py").read_text()
        install = (APP_ROOT / "install.py").read_text()
        operator = (APP_ROOT / "api" / "operator.py").read_text()
        panel = (
            APP_ROOT / "cfg_kanban" / "page" / "kanban_operator" /
            "kanban_operator.js"
        ).read_text()
        master_form = (APP_ROOT / "public" / "js" /
                       "cfg_kanban_master.js").read_text()
        hooks = (APP_ROOT / "hooks.py").read_text()

        self.assertIn("Every BOM component needs Item Operation", master_controller)
        self.assertIn("def _validate_wip_bin_rule", master_controller)
        self.assertIn("serial-controlled Item", master_controller)
        self.assertIn("def get_bom_material_flow_preview", master_controller)
        self.assertIn("def apply_master_material_flow", service)
        self.assertNotIn("operation-time consumption scanning is not enabled", service)
        self.assertIn("def prepare_material_transfer", service)
        self.assertIn("def prepare_wip_bin_consumption", service)
        self.assertIn("def prepare_material_consumption", service)
        self.assertIn("def prepare_manufacture_receipt", service)
        self.assertIn("def discard_premature_manufacture_draft", service)
        self.assertIn("def _detach_discarded_stock_entry_events", service)
        self.assertIn("Discarded Draft Stock Entry reference", service)
        self.assertIn("manufacture_receipt_wip_bin_readiness", service)
        self.assertIn("def job_card_material_readiness", service)
        self.assertIn("def _validated_operation_requesting_cycle", service)
        self.assertIn("defer_submit_for_scanning", service)
        self.assertIn("def _validated_finished_batch", service)
        self.assertIn("Operator Confirmation / Notes is required", service)
        self.assertIn("Draft {purpose} {existing} already exists", service)
        self.assertIn('@handler("Create Production Material Transfer")', gateway)
        self.assertIn('@handler("Create Production Material Consumption")', gateway)
        self.assertIn('entry.cfg_kanban_job_card = job.name', gateway)
        self.assertIn('entry.job_card = None', gateway)
        self.assertIn('"fieldname": "cfg_kanban_job_card"', install)
        self.assertIn('"fieldname": "cfg_wip_bin_return_load"', install)
        self.assertIn('"cfg_kanban_job_card": job.name', service)
        self.assertIn("coalesce(nullif(se.cfg_kanban_job_card, ''), se.job_card)", service)
        self.assertIn('@handler("Create Production Manufacture Receipt")', gateway)
        self.assertIn("def _resolve_manufacture_batch", gateway)
        self.assertIn("make_job_transfer", gateway)
        self.assertIn("make_work_order_entry", gateway)
        self.assertIn("get_stock_balance", gateway)
        self.assertIn("_assert_materials_ready_for_job_card", operator)
        self.assertIn("Automatic Job Card Start Deferred", runtime_selector)
        self.assertIn("job_card_material_readiness", runtime_selector)
        self.assertIn("def _material_control_scope", operator)
        self.assertIn("def _operation_material_flow_scope", operator)
        self.assertIn("or bool(row.cfg_wip_bin_return_load)", operator)
        self.assertIn("Production Material Control", panel)
        self.assertIn("Prepare Operation Materials", panel)
        self.assertIn("Approve and Allocate Partial WIP Bin", panel)
        self.assertIn("CFG:CMD:FULL_BIN", panel)

        wip_service = (APP_ROOT / "services" / "wip_bin_loads.py").read_text()
        self.assertIn("def _assert_partial_exception_authorized", wip_service)
        self.assertIn("WIP Bin Partial Exception Approved", wip_service)
        self.assertIn("A Kanban Supervisor with Override permission", wip_service)
        self.assertIn("def resolve_wip_bin_reconciliation", wip_service)
        self.assertIn("def _create_consumption_reconciliation", wip_service)
        self.assertIn("def _create_transfer_reconciliation", wip_service)
        self.assertIn("def _validate_transfer_recovery_correction", wip_service)
        self.assertIn("def job_card_wip_bin_close_readiness", wip_service)
        self.assertIn("OPERATION_CLOSE_BLOCK_STATUSES", wip_service)
        close_block_statuses = wip_service.split(
            "OPERATION_CLOSE_BLOCK_STATUSES = (", 1
        )[1].split(")", 1)[0]
        self.assertNotIn("Consumption Pending ERP", close_block_statuses)
        self.assertNotIn("Consumption Draft", close_block_statuses)
        self.assertIn('row.status == "Consumption Draft"', wip_service)
        self.assertIn('row.status == "Consumption Pending ERP"', wip_service)
        self.assertIn('"pending_erp_entries": pending_entries', wip_service)
        self.assertIn('"pending_wip_loads": pending_use', wip_service)
        self.assertIn("def manufacture_receipt_wip_bin_readiness", wip_service)
        self.assertIn("ACTIVE_LOAD_STATUSES", wip_service)
        self.assertIn("wip-bin-source-cancel-hold", wip_service)
        self.assertIn("Material Returned to Source", wip_service)
        self.assertIn("Material Remains in WIP after ERP Correction", wip_service)
        self.assertIn("def _validate_empty_bin_correction", wip_service)
        self.assertIn("def _release_reconciled_cycle_hold", wip_service)
        self.assertIn("WIP Bin Reconciliation Required", wip_service)
        self.assertIn("WIP Bin Reconciliation Resolved", wip_service)
        self.assertIn("job_card_wip_bin_close_readiness(job_card.name)", operator)
        self.assertIn("wip_bin_erp_posting_pending", operator)
        self.assertIn("def operation_consumption_submission_readiness", service)
        self.assertIn("erp_consumption_submission_readiness", service)
        self.assertIn('work_order.get("operations")', service)
        self.assertIn('"operation_gaps": operation_gaps', service)
        self.assertIn("required_operation_qty", service)
        self.assertIn("ERP Posting Pending", panel)
        self.assertIn("ERP Work Order operation update required", panel)
        self.assertIn("Operation use is recorded", panel)
        self.assertIn("def enable_operation_scoped_consumption_validation", wip_service)
        self.assertIn("Downstream operations are not required", service)
        self.assertNotIn("if not active:\n        return\n    detail", wip_service.split(
            "def abandon_draft_stock_entry", 1
        )[1].split("@frappe.whitelist()", 1)[0])
        self.assertIn("Settle Material Runs", panel)
        self.assertIn("material_run_job_end_pending_count", panel)
        self.assertIn("Select Job Card for Material Consumption", panel)
        self.assertIn("CFG:QTY:MATERIAL:", panel)
        self.assertIn('instruction.startsWith("+")', panel)
        self.assertIn("dialog.cfg_pending_wip_qty || dialog.get_value", panel)
        self.assertIn("classify_trace_scan", panel)
        self.assertIn("classify_wip_trace_scan", panel)
        self.assertIn("route_classified_wip_scan", panel)
        self.assertIn("cfg_held_wip_scan", panel)
        self.assertIn("cfg_pending_wip_bin_scan", panel)
        self.assertIn("arm_operator_wip_quantity", panel)
        self.assertIn("stage_operator_output_tag", panel)
        self.assertIn("def classify_trace_scan", trace_service)
        self.assertIn("def classify_wip_trace_scan", trace_service)
        self.assertIn("def _matching_wip_bin_rows", trace_service)
        self.assertIn("def _matching_wip_source_rows", trace_service)
        self.assertIn("def _resolve_output_row", trace_service)
        self.assertIn("def _bind_submitted_output_batch", trace_service)
        self.assertIn("def _submitted_output_batch_no", trace_service)
        self.assertIn("def _stock_ledger_batch_numbers", trace_service)
        self.assertIn("def _submitted_bundle_batch_numbers", trace_service)
        self.assertIn('"Stock Entry Detail"', trace_service)
        self.assertIn('"Serial and Batch Bundle"', trace_service)
        self.assertIn('"voucher_detail_no": stock_entry_detail', trace_service)
        self.assertIn("ERPNext did not assign the required Batch", trace_service)
        self.assertIn("Repeat Stage Output Tag", panel)
        self.assertIn("Output quantity {0} {1} armed", panel)
        self.assertIn("CFG:QTY:GOOD:", panel)
        self.assertIn("Empty Production Output Container", panel)
        self.assertIn("def _activate_output_container_fill", trace_service)
        self.assertIn("def _production_input_unit", trace_service)
        self.assertIn("production_output_content", trace_service)
        container_service = (APP_ROOT / "services" / "container_contents.py").read_text()
        self.assertIn("def load_production_output_content", container_service)
        self.assertIn("def unload_production_output_content", container_service)
        self.assertIn("def restore_production_output_content", container_service)
        self.assertIn("Actual Quantity Consumed", panel)
        self.assertIn('__("Actual Used")', panel)
        self.assertIn('__("Unused Return")', panel)
        self.assertIn("Confirm Unused Material Return", panel)
        self.assertIn("Prepare Manufacture Receipt", panel)
        self.assertIn("Discard Premature Draft", panel)
        self.assertIn("wip_bin_receipt_ready", panel)
        self.assertIn("CFG:CMD:ACTIVATE", panel)
        self.assertIn("CFG:CMD:PREPARE_MATERIALS", panel)
        self.assertIn("Select Job Card for Material Transfer", panel)
        self.assertIn("scanner_mode || dialog.cfg_scanner_confirmed", panel)
        self.assertIn("dialog.cfg_scanner_confirmed = true", panel)

        load_controller = (
            APP_ROOT / "cfg_kanban" / "doctype" / "cfg_kanban_wip_bin_load" /
            "cfg_kanban_wip_bin_load.py"
        ).read_text()
        load_service = (APP_ROOT / "services" / "wip_bin_loads.py").read_text()
        feedback = (APP_ROOT / "integrations" / "erp_feedback.py").read_text()
        self.assertIn("WIP Bin Load records are immutable", load_controller)
        self.assertIn("def create_transfer_load", load_service)
        self.assertIn("def allocate_transfer_bin", load_service)
        self.assertIn("def cancel_transfer_bin", load_service)
        self.assertIn("def allocate_consumption_bin", load_service)
        self.assertIn("def record_pending_consumption", load_service)
        self.assertIn("def cancel_pending_consumption", load_service)
        self.assertIn("def bind_pending_consumption_loads", load_service)
        self.assertIn("def finalize_wip_bin_consumption_entry", load_service)
        self.assertIn("def _create_wip_bin_return_draft", load_service)
        self.assertIn('event_type="WIP Bin Unused Material Return"', load_service)
        self.assertIn("def _exclude_submitted_wip_bin_returns", gateway)
        self.assertIn("_exclude_submitted_wip_bin_returns(doc", feedback)
        self.assertIn("_resolved_wip_bin_return_quantities", service)
        self.assertIn("row.manufacture_pending_qty", panel)
        ledger_schema = schemas["CFG Kanban Handling Unit Quantity Ledger"]
        ledger_event = next(
            row for row in ledger_schema["fields"] if row["fieldname"] == "event_type"
        )
        self.assertIn("WIP Bin Unused Material Return", ledger_event["options"].splitlines())
        self.assertIn("Actual consumption cannot exceed", load_controller)
        self.assertIn("def wip_bin_full_qty", load_service)
        self.assertIn("bin_unit.name, row.item_code, row.stock_uom", load_service)
        self.assertIn('"standard_qty": standard_qty', load_service)
        self.assertIn("def _consumption_row_for_ready_bin", load_service)
        self.assertIn('return doc.get("purpose") or doc.get("stock_entry_type")', load_service)
        self.assertIn("def cancel_consumption_bin", load_service)
        self.assertIn("def entry_wip_bin_rule", load_service)
        self.assertIn('"item_code": row.item_code', load_service)
        self.assertIn("The selected ERP material row has no Item Code", load_service)
        self.assertIn('entry.get("cfg_kanban_job_card")', load_service)
        self.assertIn("consumption_loads_for_row", (
            APP_ROOT / "services" / "production_trace.py"
        ).read_text())
        self.assertIn('event_type="WIP Bin Load"', load_service)
        self.assertIn('event_type="WIP Bin Load Reversal"', load_service)
        self.assertIn("def bind_consumption_draft", load_service)
        self.assertIn("def validate_job_card_bins_consumed", load_service)
        self.assertIn("def validate_job_card_wip_bin_submission", load_service)
        self.assertIn("def job_card_wip_bin_submit_readiness", load_service)
        self.assertIn("JOB_CARD_SUBMIT_BLOCK_STATUSES", load_service)
        self.assertIn('JOB_CARD_SUBMIT_BLOCK_STATUSES = ("Transfer Draft",)', load_service)
        self.assertIn("validate_job_card_wip_bin_submission", hooks)
        self.assertIn("def abandon_draft_stock_entry", load_service)
        self.assertIn("def validate_wip_bin_stock_entry", load_service)
        self.assertIn("def confirm_wip_bin_stock_entry", load_service)
        self.assertIn("def _submit_deferred_job_cards", load_service)
        self.assertIn("def submit_deferred_job_card", load_service)
        self.assertIn("enqueue_after_commit=True", load_service)
        self.assertIn("auto_submit_deferred", gateway)
        self.assertIn("job_card_wip_bin_submit_readiness(job_card.name)", gateway)
        self.assertIn("_submit_deferred_job_cards(deferred_job_cards, doc)", load_service)
        self.assertIn("def reverse_wip_bin_stock_entry", load_service)
        self.assertIn("for update", load_service.lower())
        self.assertIn("confirm_wip_bin_stock_entry(doc)", feedback)
        self.assertIn("validate_wip_bin_stock_entry(doc)", feedback)
        self.assertIn("reverse_wip_bin_stock_entry(doc)", feedback)
        self.assertIn("dialog.onhide = restore_scanner_focus", panel)
        self.assertIn("hidden.bs.modal.cfg_scanner_restore", panel)
        self.assertIn("active_command_dialog", panel)
        self.assertIn("handle_confirmation_scanner_value(active_dialog, value)", panel)
        self.assertIn('command_dialog.get_field("scanner_command")?.set_focus()', panel)
        self.assertIn("Scanner Ready — Scan Material Tag or Command", panel)
        self.assertIn("run_material_trace_scan(trace_dialog, value)", panel)
        self.assertIn('trace_dialog?.$wrapper?.is(":visible")', panel)
        self.assertIn("const direct_scan_value = String(event.currentTarget.value", panel)
        self.assertIn("await dialog.set_value(scan_field, direct_scan_value)", panel)
        self.assertIn("configure_operator_material_trace_dialog", panel)
        self.assertIn("bind_material_trace_scanner(dialog)", panel)
        self.assertIn('input.addEventListener("keydown", handler, true)', panel)
        self.assertIn('input.addEventListener("input", input_handler, true)', panel)
        self.assertIn("cfg_trace_scan_timer", panel)
        self.assertIn("cfg_pending_material_scans", panel)
        self.assertIn("Material scanner queue is full", panel)
        self.assertIn("Material scan {0} was not accepted", panel)
        self.assertIn("function toggle_dialog_field(dialog, fieldname, visible)", panel)
        self.assertIn("$(wrapper).toggle(Boolean(visible))", panel)
        self.assertNotIn(".wrapper.toggle(", panel)
        self.assertIn("dialog.cfg_trace_plan = plan", panel)
        self.assertIn("pending_inputs.length", panel)
        self.assertIn("pending_outputs.length", panel)
        self.assertIn("allocate_operator_wip_bin", panel)
        self.assertIn("Consume Ready WIP Bins", panel)
        self.assertIn("Record WIP Bin Use", panel)
        self.assertIn("Prepare ERP Consumption", panel)
        self.assertIn("record_wip_bin_consumption", panel)
        self.assertIn("cancel_recorded_wip_bin_consumption", panel)
        self.assertIn("prepare_wip_bin_consumption_dialog", panel)
        self.assertIn("render_wip_bin_reconciliations", panel)
        self.assertIn("wip_bin_reconciliation_dialog", panel)
        self.assertIn("Material Restored to Bin", panel)
        self.assertIn("Bin Empty after ERP Correction", panel)
        self.assertIn("Material Returned to Source", panel)
        self.assertIn("Material Remains in WIP after ERP Correction", panel)
        self.assertIn("source_handling_unit_scan", panel)
        self.assertIn("allocate_consumption_bin", panel)
        self.assertIn('plan.purpose === "Material Consumption for Manufacture"', panel)
        self.assertIn("item_row: consuming ? null : row.row_name", panel)
        self.assertIn("Its Item, Warehouse, UOM, Batch, and exact ERP consumption row", panel)
        self.assertIn('type="button" class="btn btn-xs btn-danger" data-cancel-operator-trace-line', panel)
        self.assertIn('type="button" class="btn btn-xs btn-danger" data-cancel-wip-bin-load', panel)
        self.assertIn('"[data-cancel-wip-bin-load]", (event)', panel)
        self.assertIn('"[data-cancel-operator-trace-line]", (event)', panel)
        self.assertIn("cancel_operator_wip_bin_load(dialog, event)", panel)
        self.assertIn("cancel_operator_trace_line(dialog, event)", panel)
        self.assertIn("hidden.bs.modal.cfg_material_trace_restore", panel)
        self.assertIn("Cancel Loaded Material", panel)
        self.assertIn("Release Loaded Material", panel)
        self.assertIn("auto-submit is waiting for the WIP-bin prerequisite", panel)
        self.assertIn("CFG:CMD:NO_SOURCE", panel)
        self.assertIn('dialog.set_value("input_scan", value)', panel)
        self.assertIn('dialog.set_value("output_scan", value)', panel)
        self.assertIn("Finished Batch (Optional)", panel)
        self.assertIn("leave blank so ERPNext generates it", panel)
        self.assertIn("async bom(frm)", master_form)
        self.assertIn("BOM material flow synchronized", master_form)
        self.assertIn("preserve_sources: true", master_form)
        hidden_items = (APP_ROOT / "services" / "hidden_items.py").read_text()
        self.assertIn('SETTINGS_DOCTYPE = "Hidden Item Settings"', hidden_items)
        self.assertIn('frappe.db.exists("DocType", doctype)', hidden_items)
        self.assertNotIn("import bagos_changes", hidden_items)
        self.assertIn("restricted_components_present", master_controller)
        self.assertIn("_protect_restricted_material_flow_rules", master_controller)
        self.assertIn("server_manage_restricted_items", service)
        self.assertIn("Restricted Material Attention", panel)
        self.assertIn("server_manage_restricted_items", gateway)
