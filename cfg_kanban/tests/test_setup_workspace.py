import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKSPACES = ROOT / "cfg_kanban" / "workspace"
SETUP_NAME = "CFG Kanban Setup and Permissions"


def load_workspace(folder):
    return json.loads((WORKSPACES / folder / (folder + ".json")).read_text())


class TestSetupWorkspace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.setup = load_workspace("cfg_kanban_setup_and_permissions")
        cls.parent = load_workspace("cfg_kanban")
        cls.targets = {
            (row["link_type"], row["link_to"])
            for row in cls.setup["links"] if row["type"] == "Link"
        }

    def test_is_visible_child_workspace_using_existing_module(self):
        self.assertEqual(self.setup["name"], SETUP_NAME)
        self.assertEqual(self.setup["title"], SETUP_NAME)
        self.assertEqual(self.setup["label"], SETUP_NAME)
        self.assertEqual(self.setup["parent_page"], self.parent["name"])
        self.assertEqual(self.setup["module"], self.parent["module"])
        self.assertEqual(self.setup["public"], 1)
        self.assertEqual(self.setup["is_hidden"], 0)
        self.assertEqual(self.setup["for_user"], "")
        self.assertEqual(self.setup["roles"], self.parent["roles"])
        self.assertEqual(self.setup["charts"], [])
        self.assertEqual(self.setup["number_cards"], [])

    def test_parent_has_rendered_same_site_setup_shortcut(self):
        shortcuts = [row for row in self.parent["shortcuts"] if row["label"] == "Setup & Permissions"]
        self.assertEqual(len(shortcuts), 1)
        shortcut = shortcuts[0]
        self.assertEqual(shortcut["type"], "URL")
        self.assertEqual(shortcut["url"], "/app/" + SETUP_NAME.lower().replace(" ", "-"))
        blocks = json.loads(self.parent["content"])
        self.assertTrue(any(block["type"] == "shortcut" and block["data"]["shortcut_name"] == shortcut["label"] for block in blocks))

    def test_directory_covers_parent_setup_and_missing_integration_settings(self):
        in_setup = False
        for row in self.parent["links"]:
            if row["type"] == "Card Break":
                in_setup = row["label"] == "Kanban Setup and Authorization"
            elif in_setup:
                self.assertIn((row["link_type"], row["link_to"]), self.targets)
        for target in (
            "CFG Kanban Permission Bridge", "CFG Kanban Operator Profile",
            "CFG Kanban Authority Role", "CFG Kanban Job Code",
            "CFG Kanban Mobile Settings", "CFG Kanban Mobile Device",
            "CFG Kanban Route Planner Settings", "CFG Kanban Dispatch Profile",
            "CFG Kanban Mobile Print Profile", "CFG Kanban Print Browser",
            "CFG Kanban Display Device", "CFG Kanban Task Schedule",
            "CFG Kanban Production Resource", "CFG Kanban Production Resource Type",
        ):
            self.assertIn(("DocType", target), self.targets)
        self.assertIn(("Page", "kanban-mobile-admin"), self.targets)

    def test_links_resolve_to_existing_parent_records_and_pages(self):
        # These four are framework-owned v15 records, not CFG custom DocTypes/pages.
        native = {("DocType", "Role"), ("DocType", "User"),
                  ("DocType", "User Permission"), ("Page", "permission-manager")}
        doctypes = {
            data["name"]: data
            for path in (ROOT / "cfg_kanban" / "doctype").glob("*/*.json")
            for data in [json.loads(path.read_text())]
        }
        pages = {
            json.loads(path.read_text())["name"]
            for path in (ROOT / "cfg_kanban" / "page").glob("*/*.json")
        }
        targets = self.targets | {(row["type"], row["link_to"]) for row in self.setup["shortcuts"]}
        for kind, target in targets - native:
            with self.subTest(kind=kind, target=target):
                if kind == "DocType":
                    self.assertIn(target, doctypes)
                    self.assertFalse(doctypes[target].get("istable"))
                else:
                    self.assertEqual(kind, "Page")
                    self.assertIn(target, pages)

    def test_rendered_groups_have_exact_counts_and_unique_targets(self):
        count = 0
        expected = None
        for row in self.setup["links"]:
            if row["type"] == "Card Break":
                if expected is not None:
                    self.assertEqual(count, expected)
                expected, count = row["link_count"], 0
            else:
                self.assertIsNotNone(expected)
                count += 1
        self.assertEqual(count, expected)
        links = [row for row in self.setup["links"] if row["type"] == "Link"]
        self.assertEqual(len(links), len(self.targets))
        for workspace in (self.setup, self.parent):
            content = json.loads(workspace["content"])
            self.assertEqual(len(content), len({block["id"] for block in content}))
            for block_type, table, field, block_field in (
                ("shortcut", "shortcuts", "label", "shortcut_name"),
                ("card", "links", "label", "card_name"),
            ):
                definitions = {row[field] for row in workspace[table]
                               if block_type != "card" or row["type"] == "Card Break"}
                rendered = [block["data"][block_field] for block in content if block["type"] == block_type]
                self.assertTrue(set(rendered).issubset(definitions))
                self.assertEqual(len(rendered), len(set(rendered)))
                if workspace is self.setup:
                    self.assertEqual(set(rendered), definitions)

    def test_singleton_settings_open_their_forms(self):
        for name in ("CFG Kanban Settings", "CFG Kanban Mobile Settings"):
            shortcut = next(row for row in self.setup["shortcuts"] if row["link_to"] == name)
            self.assertEqual(shortcut["type"], "DocType")
            self.assertNotIn("doc_view", shortcut)
            self.assertNotIn("stats_filter", shortcut)


if __name__ == "__main__":
    unittest.main()
