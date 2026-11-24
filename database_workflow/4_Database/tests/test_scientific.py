"""Test coordinate matching, composition checks and structure-quality boundaries."""

import json
import sys
import tempfile
import unittest
import zlib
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

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(BASE / "4_Database"),
    str(BASE / "3_Analysis_and_Linking"),
]
from geometry.compare import compare_payloads


def payload(species=None, cell=None, shift=0):
    # A simple ordered model for coordinate tests, not a MOF benchmark.
    return zlib.compress(
        json.dumps(
            {
                "cell": cell or [10, 11, 12, 90, 90, 90],
                "labels": species or ["C:0", "Zn:0"],
                "kinds": [0, 1],
                "fractional": [
                    [(0.1 + shift) % 1, 0.2, 0.3],
                    [(0.6 + shift) % 1, 0.7, 0.8],
                ],
                "symmetry_mode": "declared_symmetry",
            }
        ).encode()
    )


class WorkflowChecks(unittest.TestCase):
    def test_translated_coordinates(self):
        result = compare_payloads(payload(), payload(shift=0.25), timeout=10)
        self.assertEqual(result["relation"], "coordinate_equivalent")
        self.assertFalse(result["automatic_merge"])

    def test_exact_payload_needs_no_matcher_and_size_budget_is_explicit(self):
        from unittest.mock import patch

        with patch(
            "geometry.compare.structure",
            side_effect=AssertionError("matcher allocated"),
        ):
            same = compare_payloads(payload(), payload(), max_sites=1)
            self.assertEqual(same["relation"], "coordinate_equivalent")
            self.assertEqual(
                same["strict"]["method"], "identical_normalized_coordinate_payload"
            )
            deferred = compare_payloads(payload(), payload(shift=0.25), max_sites=1)
            self.assertEqual(deferred["status"], "deferred_by_site_limit")
            self.assertEqual(deferred["relation"], "unresolved")

    def test_different_chemistry_is_not_declared_same_framework(self):
        result = compare_payloads(payload(), payload(["C:0", "Cu:0"]))
        self.assertEqual(result["status"], "requires_framework_comparison")
        self.assertFalse(result["automatic_merge"])

    def test_scaled_similarity_is_not_coordinate_identity(self):
        result = compare_payloads(
            payload(), payload(cell=[10.5, 11.55, 12.6, 90, 90, 90]), timeout=10
        )
        self.assertFalse(result["strict"]["match"])
        self.assertEqual(result["relation"], "geometric_similarity_only")

    def test_missing_hydrogen_stays_qualified(self):
        result = compare_payloads(
            payload(), payload(), timeout=10, partial_hydrogen=True
        )
        self.assertEqual(result["relation"], "observed_sites_coordinate_equivalent")


class ComparisonContractChecks(unittest.TestCase):
    def test_all_stored_partial_hydrogen_labels(self):
        from geometry.compare import incomplete_hydrogen

        for metadata in [
            dict(hydrogen_policy="missing_H_not_generated"),
            dict(quality="ordered_observed_sites_H_incomplete"),
            dict(quality="ordered_heavy_atoms_H_occupancy_uncertain"),
        ]:
            self.assertTrue(incomplete_hydrogen(metadata))
        self.assertFalse(
            incomplete_hydrogen(
                dict(
                    quality="previous_ordered_model",
                    hydrogen_policy="source_reported_atoms",
                )
            )
        )

    def test_rms_and_maximum_are_distinct(self):
        from unittest.mock import patch

        from geometry.compare import comparison_metric
        from geometry.periodic_graph import structure
        from pymatgen.core.structure_matcher import StructureMatcher

        a = structure(payload())
        with patch.object(
            StructureMatcher, "get_rms_dist", return_value=(0.0005, 0.002)
        ):
            result = comparison_metric(
                a, a, dict(ltol=0.0001, stol=0.001, angle_tol=0.01, scale=False)
            )
            self.assertTrue(result["match"])
            self.assertFalse(result["maximum_displacement_within_stol"])
        with patch.object(
            StructureMatcher, "get_rms_dist", return_value=(0.002, 0.003)
        ):
            self.assertFalse(comparison_metric(a, a, dict(stol=0.001))["match"])
        with patch.object(
            StructureMatcher, "get_rms_dist", side_effect=[(0.0001, 0.0002), None]
        ):
            self.assertFalse(comparison_metric(a, a, dict(stol=0.001))["match"])

    def test_large_strict_outlier_does_not_skip_relaxed_comparison(self):
        """Low RMS with one excessive displacement is not strict equivalence."""
        from unittest.mock import patch

        weak = dict(match=True, maximum_displacement_within_stol=False)
        with patch("geometry.compare.comparison_metric", return_value=weak) as metric:
            result = compare_payloads(payload(), payload(shift=0.25))
        self.assertEqual(metric.call_count, 2)
        self.assertIn("relaxed", result)
        self.assertNotEqual(result["relation"], "coordinate_equivalent")

    def test_nan_alignment_is_never_accepted(self):
        from unittest.mock import patch

        from geometry.compare import comparison_metric
        from geometry.periodic_graph import structure
        from pymatgen.core.structure_matcher import StructureMatcher

        a = structure(payload())
        with patch.object(
            StructureMatcher, "get_rms_dist", return_value=(float("nan"), 0.001)
        ):
            self.assertFalse(comparison_metric(a, a, dict(stol=0.001))["match"])

    def test_pair_interface_qualifies_incomplete_hydrogen(self):
        from support.compare_pairs import compare_pairs

        class DB:
            def rows(self, sql):
                return [
                    dict(
                        coordinate_payload="\\x" + payload().hex(),
                        quality="ordered_observed_sites_H_incomplete",
                        hydrogen_policy="missing_H_not_generated",
                    )
                ]

        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            pairs = p / "pairs.csv"
            pairs.write_text("left,right\ncsd-deposit:LEFTAA,csd-deposit:RIGHTA\n")
            compare_pairs(pairs, DB(), p / "results.jsonl", 10)
            r = json.loads((p / "results.jsonl").read_text())
            self.assertEqual(r["relation"], "observed_sites_coordinate_equivalent")
            self.assertFalse(r["automatic_merge"])


if __name__ == "__main__":
    unittest.main()
