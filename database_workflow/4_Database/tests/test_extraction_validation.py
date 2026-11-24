"""Check source selection, input integrity and reusable extraction boundaries."""

import contextlib
import gzip
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "1_Extraction"))
from adapters.validation import read_manifest, verified_sources
from extract import main


class ExtractionValidationTests(unittest.TestCase):
    def inputs(self, root):
        """Create one locked source and a second source for selection checks."""
        (root / "table.csv").write_text("refcode,value\nABCDEF,1\n")
        source = root / "table.csv"
        (root / "lock.tsv").write_text(
            "file\tdataset\tbytes\tsha256\n"
            f"table.csv\tfirst\t{source.stat().st_size}\t"
            f"{hashlib.sha256(source.read_bytes()).hexdigest()}\n"
        )
        config = dict(
            schema_version=1,
            root=".",
            lock_file="lock.tsv",
            datasets=[
                dict(
                    id="first",
                    version="1",
                    adapter="generic",
                    files=["table.csv"],
                    verify="locked",
                ),
                dict(
                    id="other",
                    version="1",
                    adapter="generic",
                    files=["missing.csv"],
                    verify="record",
                ),
            ],
        )
        path = root / "datasets.yaml"
        path.write_text(yaml.safe_dump(config))
        return path

    def test_check_selected_source_without_creating_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self.inputs(root)
            before = sorted(p.name for p in root.iterdir())
            with contextlib.redirect_stdout(io.StringIO()) as output:
                code = main(
                    [
                        "check",
                        "--config",
                        str(config),
                        "--datasets",
                        "first",
                        "--workers",
                        "2",
                    ]
                )
            self.assertEqual(code, 0)
            result = json.loads(output.getvalue())
            self.assertTrue(result["passed"])
            self.assertEqual(result["file_count"], 1)
            self.assertEqual(result["files"][0]["verification"], "locked")
            self.assertEqual(before, sorted(p.name for p in root.iterdir()))

    def test_changed_locked_source_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self.inputs(root)
            (root / "table.csv").write_text("refcode,value\nABCDEF,2\n")
            with contextlib.redirect_stderr(io.StringIO()) as error:
                code = main(["check", "--config", str(config), "--datasets", "first"])
            self.assertEqual(code, 1)
            self.assertIn("Changed source bytes", error.getvalue())

    def test_record_mode_reports_without_asserting_old_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self.inputs(root)
            document = yaml.safe_load(config.read_text())
            document["datasets"][0]["verify"] = "record"
            config.write_text(yaml.safe_dump(document))
            (root / "table.csv").write_text("new,value\nexample,2\n")
            with contextlib.redirect_stdout(io.StringIO()) as output:
                code = main(["check", "--config", str(config), "--datasets", "first"])
            self.assertEqual(code, 0)
            self.assertEqual(
                json.loads(output.getvalue())["files"][0]["verification"], "record"
            )

    def extraction(self, folder, dataset="new_source"):
        """Create a minimal completed extraction without a fixed source roster."""
        folder.mkdir()
        records = folder / "records.jsonl.gz"
        with gzip.open(records, "wt") as stream:
            stream.write("{}\n")
        info = dict(
            dataset=dataset,
            status="complete",
            audit_only=False,
            event_file_sha256=hashlib.sha256(records.read_bytes()).hexdigest(),
        )
        (folder / "manifest.json").write_text(json.dumps(info))
        return info

    def test_new_dataset_cache_is_allowed_but_duplicates_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.extraction(root / "first")
            self.assertEqual(len(verified_sources(root)), 1)
            self.extraction(root / "second")
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                verified_sources(root)

    def test_audit_and_tampered_events_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "source"
            info = self.extraction(folder)
            info["audit_only"] = True
            (folder / "manifest.json").write_text(json.dumps(info))
            with self.assertRaisesRegex(ValueError, "complete extraction"):
                read_manifest(folder)
            info["audit_only"] = False
            (folder / "manifest.json").write_text(json.dumps(info))
            (folder / "records.jsonl.gz").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Changed extracted events"):
                read_manifest(folder)

    def test_extraction_modules_need_no_database_or_analysis_imports(self):
        code = """
import sys
sys.path.insert(0, sys.argv[1])
import extract
from adapters import validation
assert 'project' not in sys.modules
assert 'postgres' not in sys.modules
assert 'research_pipeline' not in sys.modules
"""
        subprocess.run(
            [sys.executable, "-I", "-c", code, str(BASE / "1_Extraction")],
            check=True,
            capture_output=True,
            text=True,
        )
