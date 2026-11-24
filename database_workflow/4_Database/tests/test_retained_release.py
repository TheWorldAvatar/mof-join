"""Regression tests for retaining records without inventing material identities."""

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

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE))
from interpretation import normalization as meaning
from interpretation.datasets.park.rules import procedure
from linking import reference_links as links
from support.project import module

loader = module("retained_loader_tests", BASE / "4_Database/loaders/reported.py")


class RetainedReleaseTests(unittest.TestCase):
    """Retention, interpretation and linkage must remain separate decisions."""

    def test_duplicate_rule_compares_every_source_field(self):
        seen = {}
        row = {"name": "1a", "doi": "10.1000/test", "metadata": {"page": 1}}
        self.assertIsNone(procedure(row, "first", seen)[-1])
        self.assertEqual(procedure(dict(row), "second", seen)[-1], "first")
        row["metadata"] = {"page": 2}
        self.assertIsNone(procedure(row, "third", seen)[-1])

    def test_no_doi_does_not_merge_paper_local_labels(self):
        row = {"name": "1a"}
        self.assertNotEqual(procedure(row, "a", {})[1], procedure(row, "b", {})[1])

    def test_temperature_requires_known_unit(self):
        row = {"temperature": {"Value": "80", "Unit": "C"}}
        self.assertEqual(procedure(row, "a", {})[4], 353.15)
        row["temperature"]["Unit"] = "°C1.0"
        self.assertEqual(procedure(row, "a", {})[4], 353.15)
        row["temperature"]["Unit"] = "unknown"
        self.assertIsNone(procedure(row, "b", {})[4])

    def test_variant_names_remain_distinct(self):
        self.assertEqual(meaning.name("IRMOF-1"), "mof-5")
        self.assertNotEqual(meaning.name("UiO-66"), meaning.name("UiO-66-NH2"))
        self.assertNotEqual(meaning.name("UiO-66"), meaning.name("UiO-66/GO"))
        self.assertFalse(meaning.usable_name("1a"))
        self.assertFalse(meaning.usable_name("01-Mar"))

    def test_unique_doi_metal_must_identify_product_and_family(self):
        indexes = (
            {},
            {"10.1000/p": {"AAAAAA", "BBBBBB"}},
            {"AAAAAA": {("Zn",)}, "BBBBBB": {("Cu",)}},
        )
        candidates = links.choose_links("1a", "10.1000/p", ["Zn"], *indexes)
        self.assertTrue(all(row[1] == "low" for row in candidates))
        chosen = links.choose_links(
            "1a", "10.1000/p", ["Zn"], *indexes, one_product_with_metals=True
        )
        self.assertIn(
            ("AAAAAA", "medium", "material_reference", "unique_doi_metal"), chosen
        )

    def test_name_and_paper_do_not_override_metal_conflict(self):
        indexes = (
            {"mof-5": {"AAAAAA"}},
            {"10.1000/p": {"AAAAAA"}},
            {"AAAAAA": {("Zn",)}},
        )
        result = links.choose_links("MOF-5", "10.1000/p", ["Cu"], *indexes)
        self.assertEqual(result[0][1:3], ("low", "same_paper"))

    def test_nist_composite_is_not_equal_to_reference(self):
        class FakePG:
            def rows(self, _sql):
                return [
                    dict(
                        row_id="a",
                        adsorbent_key="s",
                        adsorbent_name="UiO-66/GO",
                        paper_doi="10.1000/p",
                    )
                ]

        indexes = (
            {"uio-66": {"RUBTAK"}, "uio-66/go": {"RUBTAK"}},
            {"10.1000/p": {"RUBTAK"}},
            {},
        )
        result = list(links.nist_links(FakePG().rows(""), indexes))
        self.assertTrue(any(r[4] == "contains" for r in result))
        self.assertFalse(any(r[4] == "material_reference" for r in result))

    def test_typed_curve_has_no_required_mof_identifier(self):
        event = dict(
            record_id="x",
            locator="curve.json",
            payload={
                "isotherm_data": [{"pressure": 1}],
                "adsorbent": {"hashkey": "unlinked", "name": "unknown sample"},
            },
        )
        table, row = loader.typed_row("nist", event, {"locator": "isotherms"}, {}, {})
        self.assertEqual(table, "nist_curves")
        self.assertEqual(row[2], "unlinked")
        self.assertEqual(row[-1], 1)


if __name__ == "__main__":
    unittest.main()
