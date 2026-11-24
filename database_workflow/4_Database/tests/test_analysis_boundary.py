"""Keep scientific analysis independent of database connections and storage."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BASE / p) for p in ("3_Analysis_and_Linking", "2_Interpretation")]
from linking import reference_links


class AnalysisBoundaryTests(unittest.TestCase):
    def test_standalone_analysis_needs_no_database_modules(self):
        code = """
import sys
sys.path[:0] = sys.argv[1:]
import analyze
from geometry import compare_pairs
from structure_descriptors import runner
from linking import evidence, reference_links
assert 'project' not in sys.modules
assert 'postgres' not in sys.modules
assert not any(key.startswith('reconstruction') for key in sys.modules)
"""
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-c",
                code,
                str(BASE / "3_Analysis_and_Linking"),
                str(BASE / "2_Interpretation"),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    def test_nist_rules_accept_a_record_stream_without_merging_variants(self):
        rows = [
            dict(
                row_id="plain",
                adsorbent_key="a",
                adsorbent_name="UiO-66",
                paper_doi=None,
            ),
            dict(
                row_id="variant",
                adsorbent_key="b",
                adsorbent_name="UiO-66-NH2",
                paper_doi=None,
            ),
            dict(
                row_id="composite",
                adsorbent_key="c",
                adsorbent_name="UiO-66/GO",
                paper_doi=None,
            ),
        ]
        indexes = reference_links.reference_indexes([], [])
        result = list(reference_links.nist_links(iter(rows), indexes))
        self.assertEqual(
            [(row[1], row[2], row[4]) for row in result],
            [
                ("plain", "RUBTAK", "material_reference"),
                ("composite", "RUBTAK", "contains"),
            ],
        )
        self.assertFalse(
            any(row[7]["measured_sample_structure_resolved"] for row in result)
        )

    def test_park_conflicting_recipes_remain_candidates(self):
        csd = [
            dict(
                refcode="AAAAAA",
                paper_doi="10.1000/a",
                metals=["Zn"],
                synonyms=["MOF-5"],
            )
        ]
        indexes = reference_links.reference_indexes(csd, [])
        rows = [
            dict(
                product_id="p",
                product_label="MOF-5",
                paper_doi="10.1000/a",
                metals=metals,
            )
            for metals in (["Zn"], ["Cu"])
        ]
        before = json.dumps(rows, sort_keys=True)
        result = list(reference_links.park_links(iter(rows), indexes))
        self.assertTrue(result)
        self.assertTrue(all(row[5] == "low" for row in result))
        self.assertEqual(before, json.dumps(rows, sort_keys=True))
