"""Check source-reconstruction safety and recipes without rebuilding a database."""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BASE / "4_Database"), str(BASE / "2_Interpretation")]
from interpretation.reconstruction import names, source_values
from reconstruction import release_package, source_release


class ReconstructionTests(unittest.TestCase):
    def test_network_progress_is_local_to_run(self):
        """Replay checkpoints must not alter or leak through the shared input cache."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / "cache"
            cache.mkdir()
            runtime = SimpleNamespace(
                ROOT=root / "run",
                CACHE=cache,
                cached=lambda name: iter(
                    [{"framework_id": 1, "expected_row_sha256": "test"}]
                ),
                copy=Mock(return_value=1),
                query=Mock(
                    side_effect=[
                        "",
                        "framework_id",
                        "",
                        '{"checked":1,"missing":0,"different":0}',
                    ]
                ),
            )
            path = BASE / "3_Analysis_and_Linking/reconstruction/assignments.py"
            spec = importlib.util.spec_from_file_location("test_assignments", path)
            module = importlib.util.module_from_spec(spec)
            with patch.dict(sys.modules, {"replay_runtime": runtime}):
                spec.loader.exec_module(module)
            module.TABLES = [("frameworks", "mofs.frameworks", ["framework_id"])]
            module.main()
            self.assertEqual(list(cache.iterdir()), [])
            report = runtime.ROOT / "progress/network_replay_parity.json"
            self.assertEqual(json.loads(report.read_text())[0]["checked"], 1)

    def test_plan_does_not_read_database(self):
        """Planning exposes the complete route without touching PostgreSQL."""
        with patch.object(source_release, "Postgres", side_effect=AssertionError):
            result = source_release.plan()
        self.assertEqual(result["datasets"], 13)
        self.assertFalse(result["comparisons_repeated"])
        self.assertFalse(result["reference_database_required"])

    def test_path_escape_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("../outside", "/etc/passwd"):
                with self.assertRaises(ValueError):
                    release_package.inside(Path(tmp), name)

    def test_cache_inventory_and_bytes(self):
        """Missing, extra or changed package bytes prevent reconstruction."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "links.json"
            data.write_text("{}")
            package = {
                "files": {
                    "links.json": {"bytes": 2, "sha256": release_package.digest(data)}
                }
            }
            lock = root.parent / (root.name + ".lock.json")
            try:
                lock.write_text(json.dumps(package))
                (root / "package.json").write_text(json.dumps(package))
                with patch.object(release_package, "LOCK", lock):
                    self.assertEqual(release_package.verify_cache(root), package)
                    data.write_text("[]")
                    with self.assertRaisesRegex(ValueError, "checksum"):
                        release_package.verify_cache(root)
                    (root / "extra").touch()
                    with self.assertRaisesRegex(ValueError, "undeclared"):
                        release_package.verify_cache(root)
            finally:
                lock.unlink(missing_ok=True)

    def test_existing_database_is_never_overwritten(self):
        class Occupied:
            command = ["psql", "--dbname", "occupied"]

            @staticmethod
            def query(sql):
                return "1"

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text("{}")
            args = SimpleNamespace(dbname="occupied", resume=False)
            with patch.object(source_release, "code_signature", return_value={}):
                with self.assertRaisesRegex(ValueError, "empty"):
                    source_release.execute(args, Occupied(), root, root, root, {}, {})
            self.assertFalse((root / "run.json").exists())

    def test_unit_conversion_keeps_unknown_units_unresolved(self):
        self.assertEqual(
            source_values.convert(2, "bar", "pressure"),
            (200000.0, "Pa", "unit_normalized"),
        )
        self.assertEqual(
            source_values.convert(1, "unsupported", "pressure"),
            (None, None, "unit_unresolved"),
        )
        self.assertEqual(
            source_values.convert(True, "bar", "pressure")[2], "non_numeric_or_missing"
        )

    def test_name_variant_not_collapsed(self):
        self.assertEqual(names.normalize(" UiO - 66 "), "uio-66")
        self.assertNotEqual(names.normalize("UiO-66"), names.normalize("UiO-66-NH2"))

    def test_all_replay_modules_import_without_querying(self):
        """No imports run a restore or contact a reference database."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = dict(
                output=tmp,
                cache=tmp,
                source_exports=tmp,
                dbname="test",
                psql=["must-not-execute"],
                source_paths={},
            )
            config = root / "config.json"
            config.write_text(json.dumps(settings))
            script = """
import importlib,sys
sys.path.insert(0,sys.argv[1])
module = importlib.import_module(sys.argv[2])
if sys.argv[2] == 'restore_reference_claims':
    # Exercise dependency setup without reading inputs or contacting PostgreSQL.
    class ReachedReplay(Exception):
        pass
    def stop(*args):
        raise ReachedReplay
    module.completed = stop
    try:
        module.main()
    except ReachedReplay:
        pass
"""
            scripts = BASE / "3_Analysis_and_Linking/reconstruction"
            for path in sorted(scripts.glob("*.py")):
                with self.subTest(module=path.stem):
                    result = subprocess.run(
                        [sys.executable, "-c", script, str(scripts), path.stem],
                        env=dict(os.environ, MOFS_RECONSTRUCTION_CONFIG=str(config)),
                        text=True,
                        capture_output=True,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)

    def test_step_scripts_and_schema_exist(self):
        for _, command in source_release.STEPS:
            self.assertTrue((source_release.SCRIPTS / command[0]).is_file())
        sql = (BASE / "4_Database/schema/framework_release.sql").read_text()
        self.assertIn("CREATE TABLE mofs.frameworks", sql)
        self.assertNotIn("CREATE TABLE mofs.materials", sql)
        self.assertNotIn("CREATE SCHEMA mofs_audit", sql)
        self.assertNotIn("CREATE SCHEMA trial", sql)
        self.assertIn("CREATE TABLE mofs_source_data.spacegroup_numbers", sql)


if __name__ == "__main__":
    unittest.main()
