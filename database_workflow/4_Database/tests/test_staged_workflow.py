"""Test candidate safety, cache boundaries and complete-content comparison logic."""

import argparse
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
sys.path[:0] = [
    str(BASE),
    str(BASE / "4_Database"),
    str(BASE / "3_Analysis_and_Linking"),
    str(BASE / "2_Interpretation"),
    str(BASE / "4_Database"),
]
from adapters.validation import signature, verify_extractions
from interpretation.mapping import DATASETS, FieldMapping
from linking.candidates import add_claim, candidate_key, group_index
from reconstruction.revised_pipeline import plan
from support.workflow import verify_configuration
from validation.compare_snapshot import (
    IGNORED_COLUMNS,
    IGNORED_ROWS,
    Snapshot,
    fingerprint,
    quote,
)


class CandidateTests(unittest.TestCase):
    """Weak labels must not become identity merges or lose source distinctions."""

    def claim(self, scheme, value, scope="record"):
        """Construct a minimal typed assertion."""
        return dict(scheme=scheme, value=value, scope=scope)

    def test_refcode_variants_are_distinct(self):
        """Different full refcodes must not collapse into one family key."""
        first = candidate_key(self.claim("csd_refcode", "ABACUF"), "csd")
        second = candidate_key(self.claim("csd_refcode", "ABACUF01"), "qmof")
        self.assertNotEqual(first, second)
        self.assertIsNone(candidate_key(self.claim("csd_refcode", "10.1234/a"), "arc"))

    def test_names_keep_chemical_punctuation(self):
        """Only whitespace/case are normalized; functionalization labels survive."""
        self.assertNotEqual(
            candidate_key(self.claim("material_name", "UiO-66"), "nist"),
            candidate_key(self.claim("material_name", "UiO-66-NH2"), "ws24"),
        )

    def test_native_names_are_source_scoped(self):
        """Identical filenames alone must not join unrelated providers."""
        self.assertNotEqual(
            candidate_key(self.claim("source_name", "model_1"), "arc"),
            candidate_key(self.claim("source_name", "model_1"), "boyd"),
        )

    def test_component_claims_and_failed_mofids_do_not_link_materials(self):
        """Component chemistry and failed decompositions cannot identify MOFs."""
        self.assertIsNone(
            candidate_key(self.claim("component_smiles", "C", "component"), "bio")
        )
        self.assertIsNone(candidate_key(self.claim("mofid", "ERROR"), "qmof"))

    def test_groups_deduplicate_claims_without_merging_records(self):
        """Repeated fields must not inflate membership or create automatic merges."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            index, output = root / "index", root / "groups.gz"
            with index.open("w") as stream:
                for source, record in [("nist", "r1"), ("nist", "r1"), ("ws24", "r2")]:
                    add_claim(stream, "reported_name", "a\tb", source, record)
            counts = group_index(index, output)
            with gzip.open(output, "rt") as stream:
                group = json.loads(stream.readline())
            self.assertEqual(len(group["members"]), 2)
            self.assertEqual(group["value"], "a\tb")
            self.assertFalse(group["automatic_merge"])
            self.assertEqual(counts["reported_name:cross_source_groups"], 1)

    def test_arc_topology_column_is_not_a_filename(self):
        """ARC's misleading topology column must not group every pcu framework."""
        adapter = FieldMapping(DATASETS / "arc" / "fields.yaml")
        output = adapter.interpret(
            {"Name": "DB0-model.cif", "filename": "pcu"},
            {"locator": "all_topology_lists.csv"},
        )
        claims = output["identifiers"]
        self.assertEqual([c["value"] for c in claims], ["DB0-model"])
        geometry = adapter.interpret(
            {"filename": "DB0-model.cif"}, {"locator": "geometric_properties.csv"}
        )
        self.assertEqual(geometry["identifiers"][0]["value"], "DB0-model")

    def test_nist_does_not_use_adsorbate_names_as_materials(self):
        """An adsorbate dictionary must not be mistaken for an adsorbent catalogue."""
        profile = FieldMapping(DATASETS / "nist" / "fields.yaml")
        row = {"name": "Carbon Dioxide", "hashkey": "gas-key"}
        self.assertEqual(
            profile.interpret(row, {"locator": "x::Adsorbates"})["identifiers"], []
        )
        result = profile.interpret(row, {"locator": "x::Adsorbents"})
        self.assertEqual(len(result["identifiers"]), 2)

    def test_profile_recovers_nested_and_dotted_paths(self):
        """CSV and object identifiers use the same declared source meanings."""
        profile = FieldMapping(DATASETS / "qmof" / "fields.yaml")
        a = profile.interpret({"info": {"formula": "ZnC8H4O4"}}, {})
        b = profile.interpret({"info.formula": "ZnC8H4O4"}, {})
        self.assertEqual(a["identifiers"], b["identifiers"])
        self.assertEqual(a["partially_interpreted_fields"], ["info"])


class WorkflowTests(unittest.TestCase):
    """Reconstruction must fail closed on changed sources or incomplete caches."""

    def fixture(self, root):
        """Write a minimal complete extraction and its locked signature."""
        source = root / "sample"
        source.mkdir()
        path = source / "records.jsonl.gz"
        with gzip.open(path, "wt") as stream:
            stream.write("{}\n")
        manifest = dict(
            dataset="sample",
            version="1",
            status="complete",
            audit_only=False,
            artifacts=[],
            options={},
            counts={"records": 0},
            tables=[],
            members=[],
            event_file_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        )
        (source / "manifest.json").write_text(json.dumps(manifest))
        frozen = {"extraction_signatures": {"sample": signature(manifest)}}
        return source, manifest, frozen

    def test_cache_event_tampering_is_rejected(self):
        """A matching source manifest cannot authorize changed extraction events."""
        with tempfile.TemporaryDirectory() as temp:
            source, _, frozen = self.fixture(Path(temp))
            self.assertEqual(set(verify_extractions([source], frozen)), {"sample"})
            (source / "records.jsonl.gz").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Changed extracted events"):
                verify_extractions([source], frozen)

    def test_versions_and_missing_sources_are_rejected(self):
        """Scientific decisions cannot silently carry across versions or subsets."""
        with tempfile.TemporaryDirectory() as temp:
            source, manifest, frozen = self.fixture(Path(temp))
            manifest["version"] = "2"
            (source / "manifest.json").write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "do not cover"):
                verify_extractions([source], frozen)
            with self.assertRaisesRegex(
                ValueError, "complete pinned dataset selection"
            ):
                verify_extractions([], frozen)

    def test_yaml_version_and_adapter_changes_cannot_reuse_old_outputs(self):
        """Unchanged files cannot hide a changed user configuration."""
        manifest = dict(
            version="1", adapter="park", adapter_version="1", options={}, artifacts=[]
        )
        dataset = dict(id="park", version="2", adapter="auto", paths=[])
        with self.assertRaisesRegex(ValueError, "YAML settings differ"):
            verify_configuration([dataset], {"park": manifest})
        dataset.update(version="1", adapter="generic")
        with self.assertRaisesRegex(ValueError, "YAML settings differ"):
            verify_configuration([dataset], {"park": manifest})

    def test_plan_declares_all_cache_dependencies(self):
        """The plan must not describe cached scientific interpretation as fresh."""
        value = plan()
        self.assertFalse(value["geometry_recomputed"])
        self.assertIn("accepted release", value["base"])
        self.assertIn("reviewed identity corrections applied", value["base"])
        self.assertEqual(len(value["stages"]), 4)

    def test_identifier_quoting(self):
        """Catalogue names must be safely quoted even if they contain quotes."""
        self.assertEqual(quote('a"b'), '"a""b"')

    def test_only_installation_metadata_is_excluded(self):
        """An import timestamp may change, but its provenance/hash fields may not."""
        self.assertEqual(IGNORED_ROWS, {"mofs_clean.build_info": "key <> 'created_at'"})
        self.assertEqual(IGNORED_COLUMNS, {"mofs_recovered.imports": ["installed_at"]})

    def test_full_fingerprint_sql_uses_snapshot_and_sorted_hashes(self):
        """The comparison must read all rows, retain duplicates and avoid sampling."""
        pg = argparse.Namespace(command=["psql"], env={})
        snapshot = Snapshot.__new__(Snapshot)
        snapshot.pg, snapshot.value = pg, "00000001-00000002-1"
        data = ("a" * 64 + "\n").encode() * 2
        process = unittest.mock.MagicMock()
        process.stdout.read.side_effect = [data, b""]
        process.wait.return_value = 0
        process.__enter__.return_value = process
        with patch(
            "validation.compare_snapshot.subprocess.Popen", return_value=process
        ) as popen:
            result = fingerprint(snapshot, "mofs", "records")
        command = popen.call_args.args[0][-1]
        self.assertIn("SET TRANSACTION SNAPSHOT", command)
        self.assertIn('ORDER BY h COLLATE "C"', command)
        self.assertNotIn("LIMIT", command)
        self.assertEqual(result["rows"], 2)
        self.assertEqual(result["sha256"], hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    unittest.main()
