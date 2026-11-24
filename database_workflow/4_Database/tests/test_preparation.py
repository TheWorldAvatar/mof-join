"""Exercise preparation reuse, corruption checks and combined candidate clues."""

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
sys.path[:0] = [str(BASE / "4_Database"), str(BASE / "3_Analysis_and_Linking")]
import analyze
from linking.comparison_cache import allowed_policies
from linking.pair_queue import PairQueue
from support.project import digest
from test_analysis import rows
from test_features import configuration
from test_network import sources


class PreparationTests(unittest.TestCase):
    def test_reuse_preserves_network_without_parsing_or_native_execution(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inputs = sources(root)
            config, _ = configuration(root)
            fresh = analyze.run(
                inputs,
                root / "fresh",
                geometry="compare",
                features_config=config,
                source_roots={p.name: root for p in inputs},
                catalogue=True,
            )
            for file in root.glob("*.cif"):
                file.unlink()
            with (
                patch(
                    "linking.structural.parse_structures", side_effect=AssertionError
                ),
                patch("structure_descriptors.runner.run", side_effect=AssertionError),
                patch("geometry.compare.compare_payloads", side_effect=AssertionError),
            ):
                resumed = analyze.run(
                    inputs,
                    root / "resumed",
                    geometry="reuse",
                    features_config=config,
                    preparation_cache=root / "fresh",
                    comparison_cache=root / "fresh/comparisons.jsonl.gz",
                    catalogue=True,
                )
            self.assertEqual(fresh["network"]["counts"], resumed["network"]["counts"])
            for name in ("entities", "links", "observations"):
                self.assertEqual(
                    rows(root / "fresh/network" / (name + ".jsonl.gz")),
                    rows(root / "resumed/network" / (name + ".jsonl.gz")),
                )

    def test_changed_payload_is_rejected_before_reuse(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inputs = sources(root)
            analyze.run(
                inputs,
                root / "fresh",
                geometry="inventory",
                source_roots={p.name: root for p in inputs},
            )
            payload = next((root / "fresh/coordinate_payloads").glob("*.bin"))
            payload.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "payload checksum"):
                analyze.run(
                    inputs,
                    root / "resumed",
                    geometry="inventory",
                    preparation_cache=root / "fresh",
                )

    def test_changed_feature_file_or_limits_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inputs = sources(root)
            config, _ = configuration(root)
            analyze.run(
                inputs,
                root / "fresh",
                geometry="inventory",
                features_config=config,
                source_roots={p.name: root for p in inputs},
            )
            file = root / "fresh/features.jsonl.gz"
            file.write_bytes(file.read_bytes() + b"changed")
            with self.assertRaisesRegex(ValueError, "file checksum"):
                analyze.run(
                    inputs,
                    root / "resumed",
                    geometry="inventory",
                    preparation_cache=root / "fresh",
                    features_config=config,
                )

    def test_features_combine_without_eliminating_fallback_pairs(self):
        with tempfile.TemporaryDirectory() as temporary:
            queue = PairQueue(Path(temporary) / "pairs.sqlite")
            queue.add(("a", "b"), "coordinate_composition")
            queue.add(("y", "z"), "fragments:node_linker")
            queue.add(("c", "d"), "identifier")
            queue.add(("e", "f"), "crystalnets:SingleNodes")
            self.assertFalse(queue.add(("y", "z"), "crystalnets:AllNodes"))
            self.assertEqual(
                list(queue), [("y", "z"), ("c", "d"), ("e", "f"), ("a", "b")]
            )
            self.assertEqual(queue.summary()["composition_fallback"], 1)
            self.assertEqual(queue.summary()["fragments_and_topology"], 1)
            queue.close()

    def test_compatibility_is_bound_to_cache_code_and_validation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cache = root / "cache.jsonl.gz"
            cache.write_bytes(b"test cache")
            report = root / "validation.json"
            report.write_text(json.dumps(dict(lost_supported_matches=0)))
            review = root / "review.json"
            review.write_text(
                json.dumps(
                    dict(
                        schema_version=1,
                        current_policy="new",
                        previous_policy="old",
                        cache_sha256=digest(cache),
                        reason="same scientific rules; validated faster implementation",
                        validation=[dict(file=report.name, sha256=digest(report))],
                    )
                )
            )
            self.assertEqual(allowed_policies(cache, "new", review), {"new", "old"})
            with self.assertRaisesRegex(ValueError, "current code"):
                allowed_policies(cache, "different", review)
            cache.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "this cache"):
                allowed_policies(cache, "new", review)


if __name__ == "__main__":
    unittest.main()
