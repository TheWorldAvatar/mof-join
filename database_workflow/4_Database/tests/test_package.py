import gzip
import hashlib
import json
import sys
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
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "4_Database"))
import support.project as project
from reconstruction.commands import plan
from reconstruction.restore import assert_empty, registry_blocks
from support.postgres import text_value


class PackageChecks(unittest.TestCase):
    def test_full_release_has_thirteen_sources(self):
        p = plan()
        self.assertEqual(len(p["datasets"]), 13)
        self.assertIn("core2025", p["datasets"])
        self.assertEqual(p["mode"], "restore")

    def test_subset_does_not_silently_restore_all_sources(self):
        with self.assertRaises(ValueError):
            plan("csd,qmof")

    def test_fresh_mode_does_not_silently_reuse_saved_results(self):
        for mode in ["assemble", "recompute"]:
            with self.assertRaises(ValueError):
                plan(mode=mode)

    def test_unknown_dataset_is_rejected(self):
        with self.assertRaises(ValueError):
            plan("not_registered")

    def test_input_path_cannot_escape_package(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                project.local_path("../outside", Path(td))
            link = Path(td) / "link"
            link.symlink_to(Path(td).parent, target_is_directory=True)
            with self.assertRaises(ValueError):
                project.local_path("link/outside", Path(td))

    def test_same_size_corrupt_input_is_detected(self):
        with tempfile.TemporaryDirectory() as td:
            b = Path(td)
            (b / "4_Database/reconstruction/reference").mkdir(parents=True)
            (b / "payload").write_bytes(b"bad!")
            (b / "4_Database/reconstruction/reference/artifacts.json").write_text(
                json.dumps(
                    {
                        "artifacts": [
                            {
                                "path": "payload",
                                "bytes": 4,
                                "sha256": hashlib.sha256(b"good").hexdigest(),
                            }
                        ]
                    }
                )
            )
            with patch.object(project, "BASE", b):
                with self.assertRaises(ValueError):
                    project.check_inputs()

    def test_missing_manifest_entry_is_not_silently_skipped(self):
        with patch.object(project, "artifacts", return_value=[]):
            with self.assertRaises(ValueError):
                project.check_inputs(["required"])

    def test_existing_schema_prevents_restore(self):
        class Existing:
            def query(self, sql):
                return "1"

        with self.assertRaises(RuntimeError):
            assert_empty(Existing())

    def test_existing_source_supplement_prevents_restore(self):
        class ExistingSource:
            def query(self, sql):
                return "1" if "mofs_source_data" in sql else "0"

        with self.assertRaises(RuntimeError):
            assert_empty(ExistingSource())

    def test_existing_recovery_prevents_partial_restore(self):
        class ExistingRecovery:
            def query(self, sql):
                return "1" if "mofs_recovered" in sql else "0"

        with self.assertRaises(RuntimeError):
            assert_empty(ExistingRecovery())

    def test_current_plan_includes_automatic_acceptance_and_recovery(self):
        steps = plan()["steps"]
        self.assertIn("Apply observation acceptance/context rules", steps)
        self.assertIn("Restore recovered properties and fragments", steps)

    def test_recovery_is_a_required_pinned_input(self):
        from reconstruction.artifacts import REQUIRED

        self.assertIn("4_Database/inputs/release/recovered.postgresql.sql.gz", REQUIRED)

    def test_registry_copy_escapes_special_text(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "r.gz"
            with gzip.open(p, "wt") as f:
                f.write(
                    json.dumps(
                        {
                            "mof_id": 7,
                            "material_key": "a\tb\nc\\d",
                            "first_release": "20261021",
                        }
                    )
                    + "\n"
                )
            data = b"".join(registry_blocks(p)).decode()
            self.assertIn("7\ta\\tb\\nc\\\\d\t20261021\n", data)
            self.assertIn("SELECT setval", data)
            self.assertEqual(data.count("\n\\.\n"), 1)

    def test_registry_rejects_nonpositive_ids(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "r.gz"
            with gzip.open(p, "wt") as f:
                f.write(
                    json.dumps(
                        {"mof_id": 0, "material_key": "a", "first_release": "20261021"}
                    )
                    + "\n"
                )
            with self.assertRaises(ValueError):
                list(registry_blocks(p))

    def test_null_and_literal_null_marker_remain_distinct(self):
        self.assertEqual(text_value(None), "\\N")
        self.assertEqual(text_value("\\N"), "\\\\N")
        with self.assertRaises(ValueError):
            text_value("bad\x00text")


if __name__ == "__main__":
    unittest.main()
