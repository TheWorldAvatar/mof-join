"""Regression checks for non-MOF admission, name-only properties and Boyd pores."""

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
sys.path[:0] = [str(BASE / "3_Analysis_and_Linking"), str(BASE / "4_Database")]
import analyze
from linking.admission import exclusion_reason
from support.project import digest
from test_analysis import fixture, rows
from test_network import CIF
from test_source_interpretation import interpret


class AdmissionRegressionTests(unittest.TestCase):
    def metadata(self, composition, **kwargs):
        return dict(
            status="ordered_expanded",
            payload_sha256="a" * 64,
            composition=composition,
            volume=1000,
            sites=2,
            **kwargs,
        )

    def test_inorganic_and_metal_free_structures_are_rejected(self):
        self.assertEqual(
            exclusion_reason(self.metadata({"Al": 16, "O": 64, "P": 16})), "no_carbon"
        )
        self.assertEqual(
            exclusion_reason(self.metadata({"C": 8, "H": 6, "O": 2})), "no_metal"
        )
        self.assertIsNone(exclusion_reason(self.metadata({"C": 8, "Zn": 1})))

    def test_missing_hydrogen_is_not_an_admission_failure(self):
        row = self.metadata(
            {"C": 8, "Zn": 1}, hydrogen_policy="missing_H_not_generated"
        )
        self.assertIsNone(exclusion_reason(row))
        row["dimension_status"] = "no_periodic_component"
        self.assertEqual(exclusion_reason(row), "no_periodic_component")

    def test_bad_cells_are_rejected(self):
        for volume in (0, -1, float("nan")):
            row = self.metadata({"C": 8, "Zn": 1})
            row["volume"] = volume
            self.assertEqual(exclusion_reason(row), "invalid_cell_or_sites")

    def test_boyd_diameters_keep_raw_values_but_are_not_accepted(self):
        fields = {
            "largest_free_sphere_diameter [A]": 13.12825,
            "largest_included_sphere_diameter [A]": 13.12825,
            "largest_included_sphere_along_free_sphere_path_diameter [A]": 6.22687,
            "CO2_uptake_P0.15bar_T298K [mmol/g]": 5.955197,
        }
        result = interpret("boyd", fields)
        for observation in result["observations"]:
            if "diameter" in observation["property"]:
                self.assertIsNone(observation["value"])
                self.assertEqual(observation["raw_value"], fields[observation["field"]])
            elif observation["property"] == "adsorption_uptake":
                self.assertEqual(observation["value"], 5.955197)

    def test_name_only_association_does_not_authorize_primary_properties(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cif = root / "structure.cif"
            cif.write_text(CIF.format(a=10, b=11, c=12))
            name = dict(scheme="material_name", value="test-mof")
            local = dict(scheme="source_name", value="structure")
            first = fixture(
                root,
                "coordinates",
                [
                    dict(
                        kind="structure_reference",
                        structure_id="s",
                        identifiers=[local],
                        artifact=cif.name,
                        locator=cif.name,
                        sha256=digest(cif),
                        format=".cif",
                    ),
                    dict(
                        kind="interpreted_record",
                        record_id="r",
                        identifiers=[local, name],
                    ),
                ],
            )
            second = fixture(
                root,
                "property",
                [
                    dict(
                        kind="interpreted_record",
                        record_id="p",
                        identifiers=[name],
                        observations=[
                            dict(
                                property="crystal_density",
                                value=1,
                                unit="g/cm^3",
                                status="interpreted",
                            )
                        ],
                    ),
                ],
            )
            result = analyze.run(
                [first, second],
                root / "run",
                catalogue=True,
                source_roots={"coordinates": root, "property": root},
            )
            links = [
                r
                for r in rows(root / "run/network/links.jsonl.gz")
                if r["relation"] == "assigned_to_framework"
            ]
            self.assertEqual(
                sorted(r["status"] for r in links), ["accepted", "qualified"]
            )
            grouping = result["network"]["framework_grouping"]
            self.assertEqual(grouping["assigned_records"], 1)
            self.assertEqual(grouping["qualified_name_records"], 1)


if __name__ == "__main__":
    unittest.main()
