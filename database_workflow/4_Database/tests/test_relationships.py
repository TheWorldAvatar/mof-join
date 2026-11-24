"""Scientific admission boundaries and safe relationship reconstruction."""

import sys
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

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "4_Database"))
from reconstruction import relationships as r


def geometry(maximum=0.1):
    return dict(
        match=True,
        forward=[min(0.01, maximum), maximum],
        reverse=[min(0.01, maximum), maximum],
    )


class RelationshipChecks(unittest.TestCase):
    def test_small_rms_does_not_hide_large_atom_displacement(self):
        e = dict(
            same_reduced_composition=True,
            geometry=geometry(0.6),
            network={"match": False},
        )
        self.assertEqual(
            r.classify("geometry_similarity_only", e, arc=True)[1], "candidate"
        )

    def test_network_does_not_require_identical_geometry(self):
        e = dict(
            comparison_scope="full", geometry=geometry(0.6), network={"match": True}
        )
        self.assertEqual(
            r.classify("same_chemical_periodic_network", e),
            ("same_chemical_periodic_network", "supported"),
        )

    def test_one_bond_cutoff_is_not_robust_framework_evidence(self):
        e = dict(
            comparison_scope="full",
            geometry=geometry(),
            network={"cutoff_checks": {"1.1": {"match": True}}},
        )
        self.assertEqual(r.classify("bond_network_similarity", e)[1], "candidate")
        e["network"]["cutoff_checks"]["1.2"] = {"match": True}
        self.assertEqual(
            r.classify("bond_network_similarity", e),
            ("compatible_framework_and_geometry", "supported"),
        )

    def test_missing_hydrogen_comparison_is_not_full_identity(self):
        e = dict(
            comparison_scope="hydrogen_variant",
            geometry=geometry(),
            strict_geometry=geometry(0.0001),
            network={"match": True},
        )
        self.assertEqual(r.classify("geometry_similarity", e)[1], "candidate")

    def test_metal_normalization_does_not_establish_chemical_identity(self):
        e = dict(
            comparison_scope="metal_derivative",
            geometry=geometry(),
            network={"match": True},
        )
        self.assertEqual(
            r.classify("metal_normalized_geometry_similarity", e)[1], "candidate"
        )

    def test_refcode_conflict_overrides_positive_geometry(self):
        e = dict(
            comparison_scope="full",
            strict_geometry=geometry(0.0001),
            network={"match": True},
        )
        self.assertEqual(
            r.classify("provider_refcode_chemical_conflict", e)[1], "conflict"
        )

    def test_timeout_is_unresolved_not_negative_identity(self):
        self.assertEqual(
            r.classify(
                "unresolved", {"geometry": {"status": "TimeoutError", "match": False}}
            ),
            ("unresolved", "unresolved"),
        )

    def test_strict_coordinates_are_observed_coordinates_only(self):
        e = dict(comparison_scope="full", strict_geometry=geometry(0.0001))
        self.assertEqual(
            r.classify("same_observed_element_coordinates", e),
            ("same_observed_element_coordinates", "supported"),
        )
        e["strict_geometry"]["reverse"] = [0.0001, 0.01]
        with self.assertRaises(ValueError):
            r.classify("same_observed_element_coordinates", e)

    def test_subset_is_relationship_not_identity(self):
        e = {
            "comparison_scope": "coordinate_subset",
            "coordinate_containment": geometry(0.0001),
        }
        self.assertEqual(
            r.classify("coordinate_subset_preparation_relation", e),
            ("coordinate_subset_preparation_relation", "supported"),
        )

    def test_provenance_does_not_require_geometry_match(self):
        self.assertEqual(
            r.classify("provider_calculation_input_output", {}),
            ("provider_calculation_input_output", "supported"),
        )

    def test_excluded_source_records_are_not_reinstated(self):
        self.assertEqual(
            r.classify("provider_filename_to_retained_structure", {})[1], "candidate"
        )

    def test_false_arc_label_is_not_a_network_proof(self):
        self.assertEqual(
            r.classify(
                "network_and_geometry_supported",
                {"same_reduced_composition": True},
                arc=True,
            )[1],
            "candidate",
        )

    def test_nonfinite_geometry_is_never_accepted(self):
        self.assertFalse(r.maximum_pass(geometry(float("nan"))))
        self.assertFalse(r.maximum_pass(geometry(float("inf"))))

    def test_corrupt_artifact_prevents_database_writes(self):
        class PG:
            def query(self, _):
                raise AssertionError("Database accessed before hash check")

        with patch.object(
            r, "check_inputs", side_effect=ValueError("Corrupt artifact")
        ):
            with self.assertRaises(ValueError):
                r.install_relationships(PG(), Path("/tmp"))

    def test_wrong_base_revision_prevents_installation(self):
        class PG:
            def query(self, sql):
                return "f" if "to_regnamespace" in sql else "wrong"

            def stream(self, *args):
                raise AssertionError("Wrong release was modified")

        with (
            patch.object(r, "check_inputs"),
            patch.object(r, "digest", return_value=r.load(r.BASE / r.CONFIG)["sha256"]),
        ):
            with self.assertRaises(ValueError):
                r.install_relationships(PG(), Path("/tmp"))

    def test_reinstallation_validates_without_duplicate_insertion(self):
        class PG:
            def query(self, _):
                return "t"

            def stream(self, *args):
                raise AssertionError("Second installation writes rows")

        with (
            patch.object(r, "check_inputs"),
            patch.object(r, "digest", return_value=r.load(r.BASE / r.CONFIG)["sha256"]),
            patch.object(
                r, "validate_relationships", return_value={"passed": True}
            ) as validate,
        ):
            self.assertTrue(
                r.install_relationships(PG(), Path("/tmp"))["already_installed"]
            )
            validate.assert_called_once()


if __name__ == "__main__":
    unittest.main()
