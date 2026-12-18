import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from orca_agent import mcp as mcp_mod
from orca_agent.mentions import mention_items, parse_mentions
from orca_agent.skills import SKILLS


class TestMentions(unittest.TestCase):
    def test_parse_github_and_skill(self):
        clean, mcp, skills = parse_mentions(
            "@github @craft-anything pelajari repo ini")
        self.assertEqual(clean, "pelajari repo ini")
        self.assertEqual(mcp, ["github"])
        self.assertEqual(skills, ["craft-anything"])

    def test_unknown_mention_kept(self):
        clean, mcp, skills = parse_mentions("halo @budi apa kabar")
        self.assertEqual(clean, "halo @budi apa kabar")
        self.assertEqual((mcp, skills), ([], []))

    def test_menu_items(self):
        names = [n for n, _, _ in mention_items("git")]
        self.assertIn("github", names)
        self.assertIn("git", names)

    def test_ten_skills(self):
        self.assertEqual(len(SKILLS), 10)
        self.assertIn("craft-anything", SKILLS)


class TestMCP(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = dict(os.environ)
        os.environ["ORCA_CONFIG"] = str(Path(self.tmp.name) / "config.json")
        os.environ["ORCA_DATA_DIR"] = str(Path(self.tmp.name) / "data")
        self.tools = mcp_mod.MCPTools(Path(self.tmp.name))

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.old)
        self.tmp.cleanup()

    def test_light_package_default(self):
        self.assertEqual(mcp_mod.load_mcp_state(),
                         {"fetch", "search", "memory", "time"})

    def test_memory_roundtrip(self):
        self.tools.run("mcp__memory__memory_save",
                       {"key": "proyek", "value": "Orca Agent"})
        out = self.tools.run("mcp__memory__memory_search",
                             {"query": "orca"})
        self.assertIn("Orca Agent", out)

    def test_sqlite_read_only(self):
        db = Path(self.tmp.name) / "app.db"
        conn = sqlite3.connect(db)
        conn.execute("create table t (nama text)")
        conn.execute("insert into t values ('orca')")
        conn.commit(); conn.close()
        out = self.tools.run("mcp__sqlite__sqlite_query",
                             {"db_path": "app.db",
                              "sql": "select nama from t"})
        self.assertIn("orca", out)
        out = self.tools.run("mcp__sqlite__sqlite_query",
                             {"db_path": "app.db",
                              "sql": "delete from t"})
        self.assertIn("read-only", out)

    def test_github_needs_permission_and_intent(self):
        self.assertTrue(self.tools.needs_permission(
            "mcp__github__read_file"))
        niat = mcp_mod.intent("mcp__github__delete_repo",
                              {"repo": "a/b"})
        self.assertIn("MENGHAPUS repo a/b", niat)

    def test_github_not_connected(self):
        out = self.tools.run("mcp__github__list_repos", {})
        self.assertIn("belum terhubung", out)


if __name__ == "__main__":
    unittest.main()
