import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
from backup_instructions import PROJECTS, snapshot


class BackupTests(unittest.TestCase):
    def test_versions_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            destination = root / "backups"
            for name in PROJECTS:
                (root / name / "docs").mkdir(parents=True)
            for path in (
                "repo/README.md",
                "repo/docs/SALMON_VISION_ROADMAP.md",
                "salmon-platform/AGENTS.md",
                "salmon-platform/docs/backlog.md",
            ):
                (root / path).write_bytes(b"first")
            (root / "repo/.env").write_bytes(b"exclude")
            first = snapshot(root, destination)
            self.assertEqual(snapshot(root, destination), first)
            with ZipFile(first) as archive:
                self.assertNotIn("repo/.env", archive.namelist())
            (root / "repo/README.md").write_bytes(b"second")
            second = snapshot(root, destination)
            self.assertNotEqual(first, second)
            second.write_bytes(b"broken")
            third = snapshot(root, destination)
            self.assertNotEqual(third, second)
            with ZipFile(first) as original, ZipFile(third) as recovered:
                self.assertEqual(original.read("repo/README.md"), b"first")
                self.assertEqual(recovered.read("repo/README.md"), b"second")
            (root / "salmon-platform/AGENTS.md").write_bytes(b"")
            with self.assertRaises(RuntimeError):
                snapshot(root, destination)


if __name__ == "__main__":
    unittest.main()
