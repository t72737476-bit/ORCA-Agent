import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from orca_agent.checkpoint import Checkpoint
from orca_agent.compress import compress_output
from orca_agent.security import SecurityError, check_command, \
    redact_secrets, resolve_in_project


class TestSecurity(unittest.TestCase):
    def test_sandbox(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertEqual(resolve_in_project(root, "a.py"), root / "a.py")
            with self.assertRaises(SecurityError):
                resolve_in_project(root, "../keluar.py")

    def test_command_classification(self):
        self.assertEqual(check_command("rm -rf /"), "deny")
        self.assertEqual(check_command("ls -la"), "allow")
        self.assertEqual(check_command("rm file.txt"), "ask")

    def test_redact(self):
        self.assertNotIn("sk-1234567890abcdefghij",
                         redact_secrets("key sk-1234567890abcdefghij"))

    def test_compress_dedupes(self):
        out = compress_output("\n".join(["sama"] * 50))
        self.assertIn("berulang", out)
        self.assertLess(len(out), 100)


class TestCheckpoint(unittest.TestCase):
    def test_undo_restores(self):
        with tempfile.TemporaryDirectory() as d, \
                tempfile.TemporaryDirectory() as data:
            os.environ["ORCA_DATA_DIR"] = data
            project = Path(d)
            f = project / "a.txt"
            f.write_text("lama")
            cp = Checkpoint(project)
            cp.snapshot(f)
            f.write_text("baru")
            self.assertIn("baru", cp.diff())
            cp.undo()
            self.assertEqual(f.read_text(), "lama")


if __name__ == "__main__":
    unittest.main()
