"""Read-only fallback queue regression; SQLite fixtures, not native-site acceptance."""
import ast
import sqlite3
import unittest
from pathlib import Path
from types import SimpleNamespace


class Row(dict):
    __getattr__ = dict.get
    __setattr__ = dict.__setitem__


class TestManualTransferList(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        self.db.execute('create table "Stock Entry" (name text, company text, purpose text, '
                        'docstatus integer, posting_date text, posting_time text, modified text, '
                        'cfg_movement_manifest text, cfg_kanban_controlled integer default 0)')
        self.db.execute('create table "Stock Entry Detail" (parent text, item_code text, '
                        's_warehouse text, t_warehouse text, transfer_qty real, stock_uom text, idx integer)')
        self.db.execute('create table "CFG Kanban Material Trace" (name text, stock_entry text, status text)')
        self.queries = []
        self.profile = Row(kanban_role="Operator", view_all_responsibilities=0,
                           responsibilities=[Row(responsibility="Internal Warehouse Transfer")])
        source = Path(__file__).resolve().parents[1] / "api" / "logistics.py"
        names = {"_internal_transfer_summaries", "_responsibilities", "_can_view_all"}
        functions = [node for node in ast.parse(source.read_text()).body
                     if isinstance(node, ast.FunctionDef) and node.name in names]
        namespace = {"frappe": SimpleNamespace(get_all=self.get_all),
                     "INTERNAL_TRANSFER_RESPONSIBILITY": "Internal Warehouse Transfer",
                     "flt": lambda value: float(value or 0)}
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), "exec"), namespace)
        self.read = namespace["_internal_transfer_summaries"]

    def add(self, name, docstatus=0, manifest=None, controlled=0, modified="2026-12-27 10:00:00",
            purpose="Material Transfer", trace=None, company="FZD"):
        self.db.execute('insert into "Stock Entry" values (?,?,?,?,?,?,?,?,?)',
                        (name, company, purpose, docstatus, "2026-12-27", "10:00:00",
                         modified, manifest, controlled))
        self.db.execute('insert into "Stock Entry Detail" values (?,?,?,?,?,?,?)',
                        (name, "BAGS", "Raw Mat Stores - FZD", "F02 - FZD", 100, "Nos", 1))
        if trace:
            self.db.execute('insert into "CFG Kanban Material Trace" values (?,?,?)',
                            ("TRACE-" + name, name, trace))

    def get_all(self, doctype, *, filters, fields, order_by=None, limit_page_length=0):
        self.queries.append((doctype, dict(filters)))
        terms, args = [], []
        for field, value in filters.items():
            if isinstance(value, list):
                op, values = value
                if op == "is" and values == "not set":
                    terms.append(f'coalesce("{field}", \'\') = \'\'')
                elif op == "in":
                    terms.append('"' + field + '" in (' + ','.join('?' for _ in values) + ')')
                    args.extend(values)
                else:
                    raise AssertionError("Unexpected query operator " + op)
            else:
                terms.append('"' + field + '" = ?')
                args.append(value)
        query = 'select ' + ','.join('"' + field + '"' for field in fields) + ' from "' + doctype + '"'
        if terms:
            query += ' where ' + ' and '.join(terms)
        if order_by:
            query += ' order by ' + order_by
        if limit_page_length:
            query += ' limit ?'
            args.append(limit_page_length)
        return [Row(dict(row)) for row in self.db.execute(query, args)]

    def test_manifest_and_other_controlled_transfers_do_not_appear_as_manual_work(self):
        self.add("MAT-STE-12352", 1, "KMF-2026-00084", 1)
        self.add("MAT-STE-12353", 1, "RETURN-MANIFEST", 0)
        self.add("MAT-STE-12347", 1, controlled=1)
        self.add("MAT-STE-12340", 1, "IJV-MANIFEST", 1, company="IJV")
        self.add("KANBAN-DRAFT", manifest="PREPARED-MANIFEST", controlled=1)
        self.add("MANUAL-DRAFT")
        self.add("MANUAL-SUBMITTED", 1)
        before = self.db.total_changes
        rows = self.read(self.profile)
        self.assertEqual({r.name for r in rows}, {"MANUAL-DRAFT", "MANUAL-SUBMITTED"})
        self.assertEqual(self.db.total_changes, before, "Listing must never alter stock/history")

    def test_controlled_rows_do_not_starve_the_50_draft_or_10_recent_manual_limits(self):
        for number in range(70):
            self.add("CONTROLLED-DRAFT-" + str(number), manifest="OPEN", controlled=1)
        for number in range(30):
            self.add("CONTROLLED-DONE-" + str(number), 1, manifest="RECEIVED", controlled=1)
        for number in range(51):
            self.add("MANUAL-DRAFT-" + str(number), modified="2026-12-26 10:00:00")
        for number in range(11):
            self.add("MANUAL-DONE-" + str(number), 1, modified="2026-12-26 10:00:00")
        rows = self.read(self.profile)
        self.assertEqual(sum(r.docstatus == 0 for r in rows), 50)
        self.assertEqual(sum(r.docstatus == 1 for r in rows), 10)
        self.assertTrue(all(r.name.startswith("MANUAL-") for r in rows))
        self.assertEqual(len(self.queries), 4, "One details and one trace lookup, not per-entry queries")

    def test_erp_posting_and_manual_trace_status_are_independent(self):
        self.add("DRAFT-NO-TRACE", manifest="")
        self.add("DRAFT-TRACED", trace="Draft")
        self.add("POSTED-TRACED", 1, trace="Confirmed")
        self.add("POSTED-NO-TRACE", 1)
        rows = {row.name: row for row in self.read(self.profile)}
        self.assertEqual(rows["POSTED-TRACED"].trace_status, "Confirmed")
        self.assertEqual(rows["DRAFT-TRACED"].trace_status, "Draft")
        for name in ("DRAFT-NO-TRACE", "POSTED-NO-TRACE"):
            self.assertEqual(rows[name].trace_status, "No Manual Trace")
            self.assertIsNone(rows[name].trace)
        posted = rows["POSTED-NO-TRACE"]
        self.assertEqual(posted.erp_status, "Submitted")
        self.assertFalse(posted.can_scan)
        self.assertTrue(rows["DRAFT-NO-TRACE"].can_scan)
        self.assertEqual(posted.source_warehouses, ["Raw Mat Stores - FZD"])
        self.assertEqual(posted.destination_warehouses, ["F02 - FZD"])
        self.assertEqual(posted.total_quantity, 100)

    def test_cancelled_entries_and_other_stock_purposes_are_not_fallback_work(self):
        self.add("CANCELLED", 2)
        self.add("PRODUCTION", purpose="Manufacture")
        self.add("REPACK", 1, purpose="Repack")
        self.assertEqual(self.read(self.profile), [])
        self.assertEqual(len(self.queries), 2)

    def test_existing_operator_responsibility_gate_is_preserved(self):
        self.add("MANUAL")
        self.profile.responsibilities = []
        self.assertEqual(self.read(self.profile), [])
        self.assertEqual(self.queries, [])
        self.profile.update(kanban_role="Supervisor", view_all_responsibilities=1)
        self.assertEqual([r.name for r in self.read(self.profile)], ["MANUAL"])


if __name__ == "__main__":
    unittest.main()
