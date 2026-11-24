import io
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path[:0] = [
    str(Path(__file__).resolve().parents[2] / stage)
    for stage in (
        "1_Extraction",
        "2_Interpretation",
        "3_Analysis_and_Linking",
        "4_Database",
    )
]

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "4_Database"))
import support.package as package


class DeliveryChecks(unittest.TestCase):
    def fixture(self, base):
        for name in package.ROOT_FILES:
            p = base / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("test\n")
        for directory in package.CODE_DIRS:
            (base / directory).mkdir(exist_ok=True)
        (base / "4_Database/main.py").write_text("print(1)\n")

    def test_data_secrets_and_run_outputs_are_not_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self.fixture(base)
            for name in [
                "4_Database/inputs/release/private.sql.gz",
                "dist/private.py",
                "output/result.json",
                ".env",
                "4_Database/.env.json",
                "4_Database/__pycache__/cached.py",
            ]:
                p = base / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("private")
            files = package.code_files(base)
            self.assertNotIn("LICENSE.upstream", files)
            self.assertIn("4_Database/main.py", files)
            self.assertEqual(
                [x for x in files if x.startswith("4_Database/inputs/")],
                ["4_Database/inputs/README.md"],
            )
            self.assertFalse(
                any(
                    "private" in x or "result" in x or ".env" in x or "__pycache__" in x
                    for x in files
                )
            )

    def test_code_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self.fixture(base)
            (base / "4_Database/link.py").symlink_to(base / "4_Database/main.py")
            with self.assertRaises(ValueError):
                package.code_files(base)

    def test_same_size_code_change_breaks_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self.fixture(base)
            package.refresh_manifest(base)
            self.assertTrue(package.verify_code(base)["passed"])
            (base / "4_Database/main.py").write_text("print(2)\n")
            with self.assertRaises(ValueError):
                package.verify_code(base)

    def test_archive_contains_only_relative_regular_members(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self.fixture(base)
            buffer = io.BytesIO()
            with tarfile.open(fileobj=buffer, mode="w") as archive:
                package.add_files(archive, ["README.md", "4_Database/main.py"], base)
            buffer.seek(0)
            with tarfile.open(fileobj=buffer) as archive:
                self.assertEqual(
                    archive.getnames(),
                    ["mofs_workflow/README.md", "mofs_workflow/4_Database/main.py"],
                )
                self.assertTrue(
                    all(m.isfile() and m.mtime == 0 for m in archive.getmembers())
                )
                self.assertEqual(
                    archive.extractfile("mofs_workflow/4_Database/main.py").read(),
                    b"print(1)\n",
                )

    def test_standalone_archive_retains_repository_license(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / "database_workflow"
            base.mkdir()
            notice = b"Original copyright and licence notice\n"
            (root / "LICENSE").write_bytes(notice)
            buffer = io.BytesIO()
            with tarfile.open(fileobj=buffer, mode="w") as archive:
                package.add_license(archive, base)
            buffer.seek(0)
            with tarfile.open(fileobj=buffer) as archive:
                self.assertEqual(
                    archive.extractfile("mofs_workflow/LICENSE").read(), notice
                )

    def test_existing_delivery_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            p = out / "keep"
            p.write_text("existing")
            with self.assertRaises(ValueError):
                package.build(out)
            self.assertEqual(p.read_text(), "existing")


if __name__ == "__main__":
    unittest.main()
