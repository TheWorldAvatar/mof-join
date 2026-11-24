"""Check candidate endpoint meaning, input integrity and cache independence."""

import gzip
import hashlib
import io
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
sys.path[:0] = [str(BASE / "3_Analysis_and_Linking"), str(BASE / "4_Database")]
import analyze
from linking import source_relations


def fixture(root, dataset, rows, folder=None):
    """Write a checksummed interpretation in an arbitrary directory."""
    directory = root / (folder or dataset)
    directory.mkdir()
    source = directory / "interpreted.jsonl.gz"
    with gzip.open(source, "wt") as stream:
        for row in rows:
            value = dict(schema_version=1, dataset=dataset, version="v1", **row)
            stream.write(json.dumps(value) + "\n")
    counts = {
        key: sum(r["kind"] == kind for r in rows)
        for key, kind in (
            ("records", "interpreted_record"),
            ("structure_references", "structure_reference"),
            ("source_issues", "source_issue"),
        )
    }
    manifest = dict(
        schema_version=1,
        dataset=dataset,
        version="v1",
        status="complete",
        rule_id="test",
        counts=counts,
        output_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
    )
    (directory / "manifest.json").write_text(json.dumps(manifest))
    return directory


def rows(path):
    """Read compressed output for semantic checks."""
    with gzip.open(path, "rt") as stream:
        return [json.loads(line) for line in stream]


class AnalysisTests(unittest.TestCase):
    """Candidate links preserve source identity and never authorize merges."""

    def test_file_identifiers_join_records_without_saved_bundle(self):
        """A row can find its CIF even when both use the same local ID."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            identifier = dict(scheme="source_name", value="example")
            source = fixture(
                root,
                "sample",
                [
                    dict(
                        kind="interpreted_record",
                        record_id="same-id",
                        identifiers=[identifier],
                    ),
                    dict(
                        kind="structure_reference",
                        structure_id="same-id",
                        sha256="a" * 64,
                        identifiers=[identifier],
                    ),
                    dict(kind="source_issue"),
                ],
                "arbitrary-folder",
            )
            with patch(
                "support.project.check_inputs",
                side_effect=AssertionError("No archive needed"),
            ):
                result = analyze.run([source], root / "output")
            groups = rows(root / "output/candidate_groups.jsonl.gz")
            self.assertEqual(len(groups), 1)
            self.assertEqual(
                {m["kind"] for m in groups[0]["members"]}, {"record", "structure"}
            )
            self.assertFalse(groups[0]["automatic_merge"])
            self.assertFalse(groups[0]["property_transfer"])
            self.assertEqual(set(result["discovery"]["datasets"]), {"sample"})
            self.assertEqual(
                result["discovery"]["datasets"]["sample"]["source_issues"], 1
            )
            self.assertNotIn("saved_geometry", result)

    def test_self_exclusion_uses_dataset_and_kind(self):
        """Equal IDs from another source or another endpoint type remain targets."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            key = ("csd_refcode", "ABCDEF")
            with (root / "index").open("w") as stream:
                for dataset, kind in [
                    ("left", "record"),
                    ("right", "record"),
                    ("left", "structure"),
                ]:
                    source_relations.declaration(
                        stream, key, dataset, "same-id", kind, {}
                    )
                source_relations.proposal(
                    stream,
                    io.StringIO(),
                    dict(dataset="left", record_id="same-id", source={}),
                    dict(
                        relation="source_reference",
                        target={"scheme": "csd_refcode", "value": "ABCDEF"},
                    ),
                    key,
                )
            source_relations.resolve(root / "index", root / "output.gz")
            result = rows(root / "output.gz")[0]
            self.assertEqual(result["target_count"], 2)
            self.assertEqual(result["target_cardinality"], "multiple")
            self.assertEqual(
                {(t["dataset"], t["kind"]) for t in result["targets"]},
                {("right", "record"), ("left", "structure")},
            )

    def test_duplicate_dataset_inputs_are_rejected(self):
        """Different folder names cannot hide duplicate dataset inputs."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            a, b = [fixture(root, "sample", [], folder) for folder in ("a", "b")]
            with self.assertRaisesRegex(ValueError, "Duplicate dataset"):
                analyze.run([a, b], root / "output")
            self.assertTrue((root / "output/FAILED.json").exists())

    def test_bad_version_unknown_event_and_checksum_fail(self):
        """Inconsistent interpretations must not silently contribute links."""
        for invalid in ("version", "kind", "checksum"):
            with self.subTest(invalid=invalid), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                source = fixture(root, "sample", [dict(kind="source_issue")])
                manifest_path = source / "manifest.json"
                manifest = json.loads(manifest_path.read_text())
                if invalid == "version":
                    manifest["version"] = "v2"
                elif invalid == "checksum":
                    manifest["output_sha256"] = "0" * 64
                else:
                    event = source / "interpreted.jsonl.gz"
                    with gzip.open(event, "wt") as stream:
                        stream.write(
                            json.dumps(
                                dict(
                                    dataset="sample",
                                    version="v1",
                                    schema_version=1,
                                    kind="unexpected",
                                )
                            )
                            + "\n"
                        )
                    manifest["output_sha256"] = hashlib.sha256(
                        event.read_bytes()
                    ).hexdigest()
                manifest_path.write_text(json.dumps(manifest))
                with self.assertRaises(ValueError):
                    analyze.run([source], root / "output")
                self.assertFalse((root / "output/manifest.json").exists())

    def test_empty_selection_fails(self):
        """No inputs must not be reported as a successful analysis."""
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "No interpretation"):
                analyze.run([], Path(temp) / "output")

    def test_shared_paper_is_not_structural_evidence(self):
        """Publication matches are labelled separately from structure evidence."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sources = [
                fixture(
                    root,
                    dataset,
                    [
                        dict(
                            kind="interpreted_record",
                            record_id="r1",
                            identifiers=[dict(scheme="doi", value="10.1234/example")],
                        )
                    ],
                )
                for dataset in ("a", "b")
            ]
            analyze.run(sources, root / "output")
            group = rows(root / "output/candidate_groups.jsonl.gz")[0]
            self.assertEqual(group["evidence_type"], "shared_publication")
            self.assertFalse(group["property_transfer"])


if __name__ == "__main__":
    unittest.main()
