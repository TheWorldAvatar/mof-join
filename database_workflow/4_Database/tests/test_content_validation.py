"""Verify evidence-dependent property decisions and duplicate-sensitive comparison."""

import importlib.util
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

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BASE / "2_Interpretation"), str(BASE / "4_Database")]
from interpretation.geometry_checks import resolve
from test_source_interpretation import interpret
from validation.compare_content import difference


class ContentValidationTests(unittest.TestCase):
    """Retain ambiguities and reject mismatched evidence instead of inventing values."""

    def test_area_check_requires_independent_complete_geometry(self):
        """Recover swapped area meanings only when cell volume/density support them."""
        fields = {
            "Zeopp": {
                "ASA": 100,
                "GSA": 1000,
                "VSA": 500,
                "density": 2,
                "NASA": 0,
                "NGSA": 0,
                "NVSA": 0,
            }
        }
        row = interpret("core2025", fields)
        row.update(dataset="core2025", raw_source=dict(payload=fields, headers=None))
        original = json.dumps(row, sort_keys=True)
        geometry = dict(
            quality="ordered_as_provided",
            volume=1000,
            density=2,
            payload_sha256="verified_geometry",
        )
        values = {o["property"]: o for o in resolve(row, geometry)}
        grav = values["accessible_surface_area_gravimetric"]
        self.assertEqual(grav["value"], 500)
        self.assertEqual(grav["status"], "interpreted")
        self.assertEqual(grav["context"]["value_field"], "Zeopp.VSA")
        self.assertEqual(json.dumps(row, sort_keys=True), original)
        geometry["quality"] = "ordered_observed_sites_H_incomplete"
        withheld = {o["property"]: o for o in resolve(row, geometry)}
        self.assertIsNone(withheld["accessible_surface_area_gravimetric"]["value"])

    def test_csd_values_require_matching_structure_snapshot(self):
        """An API version/snapshot mismatch cannot silently supply accepted pores."""
        fields = dict(
            record_kind="stored_csd_pores",
            refcode="ABCDEF",
            source_cif_matches=True,
            csd_version_matches=True,
            values=dict(
                pore_limiting_diameter=3,
                max_pore_diameter=5,
                num_percolated_dimensions=3,
            ),
        )
        obs = interpret("csd", fields)["observations"]
        self.assertEqual(len(obs), 3)
        self.assertTrue(all(o["status"] == "interpreted" for o in obs))
        fields["source_cif_matches"] = False
        self.assertTrue(
            all(o["value"] is None for o in interpret("csd", fields)["observations"])
        )
        fields["source_cif_matches"] = True
        fields["values"]["pore_limiting_diameter"] = 6
        obs = interpret("csd", fields)["observations"]
        self.assertEqual(
            sum(o["status"] == "diameter_order_unresolved" for o in obs), 2
        )

    def test_csd_export_record_and_file_share_the_full_identifier(self):
        """Source metadata and stored pores must reach their own exported CIF."""
        from interpretation.registry import resolve as interpreter

        adapter = interpreter("csd")[1]
        record = adapter.interpret({"refcode": "ABCDEF01"}, {"locator": "file.json"})
        self.assertIn(
            ("source_name", "ABCDEF01"),
            [(c["scheme"], c["value"]) for c in record["identifiers"]],
        )
        claims = adapter.structure_claims({"locator": "entries.zip!ABCDEF01.cif"})
        self.assertIn(
            ("csd_refcode", "ABCDEF01"), [(c["scheme"], c["value"]) for c in claims]
        )
        self.assertEqual(
            len(adapter.structure_claims({"locator": "entries.zip!MOF-5.cif"})), 1
        )

    def test_multiset_comparison_detects_removed_duplicate(self):
        """Equal distinct values do not hide an accidentally dropped observation."""
        with tempfile.TemporaryDirectory() as temporary:
            left, right = (Path(temporary) / name for name in ("old", "new"))
            left.write_text('["a"]\n["a"]\n["b"]\n')
            right.write_text('["a"]\n["b"]\n["c"]\n')
            result = difference(left, right)
            self.assertEqual(
                (result["common"], result["missing"], result["additional"]), (2, 1, 1)
            )

    def test_csd_collector_does_not_invent_missing_values(self):
        """Only stored finite values are exported; failed fields remain explicit."""
        spec = importlib.util.spec_from_file_location(
            "collector", BASE / "1_Extraction/adapters/csd.py"
        )
        collector = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(collector)
        from types import SimpleNamespace

        analyser = SimpleNamespace(pore_limiting_diameter=float("nan"))
        entry = SimpleNamespace(
            to_string=lambda _: "cif",
            calculated_properties=SimpleNamespace(pore_analyser=analyser),
        )
        reader = SimpleNamespace(entry=lambda _: entry)
        result = collector.read_entry(reader, "ABCDEF", "mismatching_sha", True)
        self.assertFalse(result["source_cif_matches"])
        self.assertEqual(result["status"], "partial")
        self.assertFalse(result["values"])
        self.assertEqual(len(result["errors"]), 5)
