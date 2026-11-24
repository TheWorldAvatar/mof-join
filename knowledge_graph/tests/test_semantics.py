#!/usr/bin/env python3
"""Regression tests for comparison logic and semantic safeguards, without a live server."""

import unittest
from pathlib import Path

from questions.client import equal, spearman
from questions.details import comparison_analysis


class Checks(unittest.TestCase):
    def test_row_multiplicity_matters(self):
        self.assertFalse(equal([{"x": 1}, {"x": 1}], [{"x": 1}]))

    def test_unbound_matches_null(self):
        self.assertTrue(equal([{"x": 1, "y": None}], [{"x": 1}]))

    def test_numeric_precision(self):
        self.assertTrue(equal([{"x": 1.000000001}], [{"x": 1.0}]))

    def test_ids_are_exact(self):
        self.assertFalse(equal([{"id": 947640}], [{"id": 947641}]))

    def test_strings_are_not_numbers(self):
        self.assertFalse(equal([{"x": "3"}], [{"x": 3}]))

    def test_rank_ties(self):
        r = spearman(
            [
                dict(
                    pld=x,
                    lcd=x,
                    void_fraction=x,
                    surface_area=x,
                    pore_volume=x,
                    uptake=y,
                )
                for x, y in [(1, 3), (1, 3), (2, 2), (3, 1)]
            ]
        )
        self.assertAlmostEqual(r["pld"]["rho"], -1)

    def test_missing_diameter_does_not_block_other_correlations(self):
        r = spearman(
            [
                dict(
                    pld=None,
                    lcd=None,
                    void_fraction=x,
                    surface_area=x,
                    pore_volume=x,
                    uptake=y,
                )
                for x, y in [(1, 3), (2, 2), (3, 1)]
            ]
        )
        self.assertEqual(r["pld"]["pairs"], 0)
        self.assertEqual(r["void_fraction"]["pairs"], 3)
        self.assertAlmostEqual(r["void_fraction"]["rho"], -1)

    def test_method_pairing_does_not_cross_materials(self):
        rows = [
            dict(id=i, source=s, method=s, mean=v)
            for i, a, b in [(1, 1, 4), (2, 2, 3), (3, 3, 2)]
            for s, v in [("csd", a), ("core2025", b)]
        ]
        rows.append(dict(id=4, source="csd", method="csd", mean=100))
        result = comparison_analysis(rows)["comparisons"][0]
        self.assertEqual(result["framework_pairs"], 3)
        self.assertAlmostEqual(result["spearman"], -1)
        self.assertEqual(result["median_core_minus_csd_angstrom"], 1)

    def test_no_unsupported_identity_inference(self):
        ttl = (
            Path(__file__).resolve().parents[1] / "ontology/base/ontology.ttl"
        ).read_text()
        self.assertNotIn("a owl:InverseFunctionalProperty", ttl)
        self.assertNotIn("owl:AllDisjointClasses", ttl)

    def test_all_contracts_have_both_queries(self):
        b = Path(__file__).resolve().parents[1] / "questions/competency"
        for i in range(1, 22):
            for ext in ("sql", "rq"):
                self.assertTrue((b / "queries" / f"G{i:02d}.{ext}").exists())


if __name__ == "__main__":
    unittest.main()
