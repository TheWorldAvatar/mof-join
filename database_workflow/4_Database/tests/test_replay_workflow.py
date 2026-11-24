"""Replay stages reject missing evidence, changed outputs and hidden calculations."""

import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(BASE / s)
    for s in (
        "1_Extraction",
        "2_Interpretation",
        "3_Analysis_and_Linking",
        "4_Database",
    )
]
from interpretation.bundles import digest, read_rows, save, write_rows
from interpretation.replay import prepare_source
from linking.replay import prepare as link
from loaders.replay import verify
from reconstruction.replay_contract import RULES
from validation.compare_snapshot import fingerprint


class ReplayTests(unittest.TestCase):
    def test_interpretation_preserves_records_without_assigning_materials(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "source.gz"
            events = [
                dict(
                    kind="table",
                    table_id="t",
                    artifact="source",
                    locator="table",
                    headers=None,
                )
            ]
            for ordinal in range(3):
                events.append(
                    dict(
                        kind="record",
                        table_id="t",
                        record_id=str(ordinal),
                        ordinal=ordinal,
                        locator=str(ordinal),
                        payload={"name": "Unknown"},
                        content_sha256="h" + str(ordinal),
                        blank=False,
                    )
                )
            with gzip.open(path, "wt") as stream:
                for row in events:
                    stream.write(json.dumps(row) + "\n")
            manifest = dict(
                dataset="park", counts={"records": 3}, event_file_sha256=digest(path)
            )
            result = prepare_source(path, manifest, root / "out", {}, limit=2)
            self.assertTrue(result["rehearsal"])
            self.assertEqual(result["records"]["rows"], 2)
            rows = list(read_rows(root / "out", result["records"]))
            self.assertEqual(rows[0][5], {"name": "Unknown"})
            self.assertEqual(result["typed"]["park"]["rows"], 2)

    def test_missing_or_modified_calculation_evidence_stops_loading(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            save(
                root / "manifest.json",
                dict(
                    kind="release_connection_network",
                    status="complete",
                    rehearsal=True,
                    frozen_base=dict(artifacts=[], rules={}),
                ),
            )
            with patch("loaders.replay.artifacts", return_value=[]):
                with self.assertRaisesRegex(ValueError, "rule inventory"):
                    verify(root, rehearsal=True)

    def test_rehearsal_cannot_be_promoted_to_full_release(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            save(
                root / "manifest.json",
                dict(
                    kind="release_connection_network", status="complete", rehearsal=True
                ),
            )
            with self.assertRaisesRegex(ValueError, "rehearsal"):
                verify(root, rehearsal=False)

    def test_network_uses_interpreted_subjects_without_native_tools(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "interpreted"
            (source / "nist").mkdir(parents=True)
            curve = [
                "row",
                "iso",
                "sample",
                "UiO-66",
                "10.1/example",
                "experiment",
                298,
                "bar",
                "mmol/g",
                [{"name": "Carbon Dioxide"}],
                2,
            ]
            item = write_rows(source / "nist" / "nist_curves.jsonl.gz", [curve])
            save(
                source / "manifest.json",
                dict(
                    status="complete",
                    kind="release_interpretation",
                    rehearsal=True,
                    sources={"nist": {"typed": {"nist_curves": item}}},
                ),
            )
            with patch.dict(sys.modules, {"pymatgen": None, "rdkit": None}):
                result = link(source, root / "network", {}, [], [])
            rows = list(read_rows(root / "network", result["reference_links"]))
            self.assertEqual(rows[0][2], "RUBTAK")
            self.assertEqual(
                result["calculations"],
                {"StructureMatcher": 0, "MOFid": 0, "CrystalNets": 0},
            )
            (root / "network" / result["reference_links"]["file"]).write_bytes(
                b"broken"
            )
            with self.assertRaisesRegex(ValueError, "Changed"):
                list(read_rows(root / "network", result["reference_links"]))

    def test_comparison_ignores_only_operational_source_manifest_fields(self):
        snapshot = Mock()
        snapshot.prefix.return_value = "BEGIN;"
        snapshot.pg.command = ["psql"]
        process = MagicMock()
        process.stdout.read.side_effect = [b""]
        process.wait.return_value = 0
        process.__enter__.return_value = process
        with patch(
            "validation.compare_snapshot.subprocess.Popen", return_value=process
        ) as popen:
            fingerprint(snapshot, "mofs_reported", "sources", revised=True)
        sql = popen.call_args.args[0][-1]
        self.assertIn("manifest,event_file_sha256", sql)
        self.assertNotIn("manifest,artifacts", sql)
        self.assertNotIn("manifest,version", sql)
        self.assertNotIn("manifest,counts", sql)

    def test_rule_inventory_includes_identity_policy_and_structural_evidence(self):
        self.assertTrue(any("accepted_release.json" in p for p in RULES))
        self.assertTrue(any("reviewed_evidence/records/arc" in p for p in RULES))


class ReplayCommandTests(unittest.TestCase):
    def test_full_replay_never_inherits_rehearsal_limit(self):
        sys.path.insert(0, str(BASE))
        from workflow import main

        seen = []

        def run(args):
            seen.append(args.rehearsal_limit)
            return {"status": "fixture"}

        with patch("support.replay_workflow.run", side_effect=run):
            self.assertEqual(
                main(
                    [
                        "run",
                        "--mode",
                        "replay",
                        "--dbname",
                        "test",
                        "--output",
                        "/tmp/not_created",
                    ]
                ),
                0,
            )
        self.assertEqual(seen, [0])

    def test_rehearsal_requires_an_isolated_server(self):
        sys.path.insert(0, str(BASE))
        from workflow import main

        with self.assertRaises(SystemExit):
            main(
                [
                    "rehearse",
                    "--mode",
                    "replay",
                    "--output",
                    "/tmp/not_created",
                    "--host",
                    "localhost",
                ]
            )


if __name__ == "__main__":
    unittest.main()
