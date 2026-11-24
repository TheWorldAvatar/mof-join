"""Reconstruct a Framework network from source files and coordinate-free decisions."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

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
import analyze
from adapters.config import load
from decision_cache.bundle import freeze, verify
from decision_cache.contract import no_coordinates, table_digest
from decision_cache.replay import run
from extract import worker
from interpretation.runner import run as interpret
from linking.network import read_rows
from test_features import configuration
from test_network import CIF


def example(root):
    """Extract real CSV/CIF inputs and interpret explicit field definitions."""
    definitions, inputs = [], []
    for name in ("b", "a"):
        (root / f"{name}.cif").write_text(CIF.format(a=10, b=11, c=12))
        (root / f"{name}.csv").write_text(
            f"name,refcode,density\n{name},ABCDEF,1.23456789\nunlinked,,9.87654321\n"
        )
        mapping = dict(
            schema_version=1,
            dataset=name,
            version=1,
            identifiers=[
                dict(field="name", scheme="source_name"),
                dict(field="refcode", scheme="csd_refcode"),
            ],
            properties=[dict(field="density", property="density", unit="g/cm^3")],
        )
        (root / f"{name}.yaml").write_text(yaml.safe_dump(mapping))
        definitions.append(
            dict(
                id=name,
                version="1",
                adapter="generic",
                verify="record",
                files=[f"{name}.csv", f"{name}.cif"],
                interpretation=dict(mapping=f"{name}.yaml"),
            )
        )
    config = root / "datasets.yaml"
    config.write_text(
        yaml.safe_dump(dict(schema_version=1, root=".", datasets=definitions))
    )
    (root / "extraction").mkdir()
    (root / "interpretation").mkdir()
    for d in load(config):
        extracted, interpreted = (
            root / "extraction" / d["id"],
            root / "interpretation" / d["id"],
        )
        worker(d, root / "extraction", False, "test")
        interpret(extracted, interpreted, mapping_path=root / f"{d['id']}.yaml")
        inputs.append(interpreted)
    features, _ = configuration(root)
    analyze.run(
        inputs,
        root / "analysis",
        geometry="compare",
        source_roots={d["id"]: root for d in definitions},
        catalogue=True,
        features_config=features,
    )
    freeze(root / "analysis", list(reversed(inputs)), config, root / "cache")
    (root / "fragment_tool").unlink()
    return config, inputs


class DecisionCacheTests(unittest.TestCase):
    def test_saved_database_replay_is_not_a_source_decision_cache(self):
        """Reject a snapshot-dependent release before touching sources or output."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "manifest.json").write_text(
                json.dumps(
                    {
                        "status": "complete",
                        "kind": "release_connection_network",
                        "frozen_base": {"artifacts": []},
                    }
                )
            )
            with self.assertRaisesRegex(ValueError, "database snapshot"):
                freeze(root, [], root / "unused.yaml", root / "cache")
            self.assertFalse((root / "cache").exists())

    def test_replay_and_reject_changed_inputs(self):
        """Preserve Framework IDs and unlinked observations without new matching."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config, inputs = example(root)
            with patch(
                "analyze.compare_structures",
                side_effect=AssertionError("No comparisons allowed"),
            ):
                result = run(inputs, root / "cache", config, root / "rebuilt")
            self.assertEqual(result["expensive_calculations"], 0)
            for table in ("entities", "links", "observations"):
                self.assertEqual(
                    table_digest(root / "analysis/network" / f"{table}.jsonl.gz"),
                    table_digest(root / "rebuilt/network" / f"{table}.jsonl.gz"),
                )
            entities = list(read_rows(root / "rebuilt/network/entities.jsonl.gz"))
            self.assertTrue(any(r["kind"] == "framework" for r in entities))
            self.assertTrue(any(r["kind"] == "chemical_fragment" for r in entities))
            structures = [r for r in entities if r["kind"] == "structure"]
            self.assertTrue(
                all("coordinate_payload_base64" in r["payload"] for r in structures)
            )
            self.assertFalse(any(r["kind"] == "material" for r in entities))
            for path in (root / "cache").glob("*.jsonl.gz"):
                for row in read_rows(path):
                    no_coordinates(row)
                    self.assertNotIn("9.87654321", json.dumps(row))
            (root / "a.csv").write_text("changed source")
            with self.assertRaisesRegex(ValueError, "exactly the cached"):
                run(inputs, root / "cache", config, root / "changed")
            cachefile = root / "cache/links.jsonl.gz"
            cachefile.write_bytes(cachefile.read_bytes() + b"changed")
            with self.assertRaisesRegex(ValueError, "Changed decision file"):
                verify(root / "cache")

    def test_coordinate_payload_rejected(self):
        for value in ({"fractional": [0, 0, 0]}, {"text": "_atom_site_label"}):
            with self.assertRaises(ValueError):
                no_coordinates(value)


if __name__ == "__main__":
    unittest.main()
