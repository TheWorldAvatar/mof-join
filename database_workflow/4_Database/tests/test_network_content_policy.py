"""Reject source data hidden in otherwise valid reconstruction bindings."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reconstruction.network_contract import CALCULATED_METHODS, EXPORTS, FIELDS
from reconstruction.network_policy import check_row
from validation.network_package import verify


def row(table, **values):
    """Create a shape-valid binding to isolate each content rejection."""
    result = dict.fromkeys(FIELDS[table])
    result.update(values)
    return result


class NetworkContentPolicyTests(unittest.TestCase):
    def test_no_provider_property_exports(self):
        self.assertNotIn("provider_calculated_pores", EXPORTS)
        self.assertNotIn("ccdc_cell_metadata", EXPORTS)
        self.assertNotIn("reported_sources", EXPORTS)
        self.assertNotIn("within_row_density_ratios_v1", CALCULATED_METHODS)
        for name, fields in FIELDS.items():
            self.assertTrue(
                {"context_json", "raw_json", "payload_json", "evidence"}.isdisjoint(
                    fields
                ),
                name,
            )

    def test_added_source_context_is_rejected(self):
        value = row("procedure_bindings", context_json='{"temperature":393.15}')
        with self.assertRaisesRegex(ValueError, "Undeclared"):
            check_row("procedure_bindings", value)

    def test_provider_calculation_is_not_our_calculation(self):
        for method in (
            "CoRE2025 provider Zeo++ calculation; probe/protocol not harmonized",
            "CCDC stored calculated pore properties",
            "stage07:CCDC API cell metadata",
            "within_row_density_ratios_v1",
        ):
            value = row("calculated_observations", method=method, value=1.23)
            with self.assertRaisesRegex(ValueError, "Only our"):
                check_row("calculated_observations", value)

    def test_local_calculated_result_is_allowed(self):
        value = row("calculated_observations", method=CALCULATED_METHODS[0], value=1.23)
        check_row("calculated_observations", value)

    def test_nested_temperature_is_rejected(self):
        value = row(
            "structural_assertions",
            analysis_metrics={"geometry": {"match": True, "temperature": 298}},
        )
        with self.assertRaisesRegex(ValueError, "nested comparison"):
            check_row("structural_assertions", value)

    def test_comparison_metrics_remain_allowed(self):
        value = row(
            "structural_assertions",
            analysis_metrics={
                "geometry": {"match": True, "forward": [0.01, 0.02]},
                "inventories": [{"C": 12, "Zn": 2}],
            },
        )
        check_row("structural_assertions", value)

    def test_json_inside_string_cannot_bypass_policy(self):
        value = row("reference_claims", method='{"temperature":298}')
        with self.assertRaisesRegex(ValueError, "Opaque JSON"):
            check_row("reference_claims", value)

    def test_cif_inside_string_cannot_bypass_policy(self):
        value = row("entries", native_key="data_sample\n_cell_length_a 10.0")
        with self.assertRaisesRegex(ValueError, "CIF content"):
            check_row("entries", value)

    def test_unknown_fragment_origin_is_rejected(self):
        value = row(
            "fragment_runs", method_commit="provider-export", calculated_identifiers={}
        )
        with self.assertRaisesRegex(ValueError, "verified local"):
            check_row("fragment_runs", value)

    def test_legacy_manifest_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "manifest.json").write_text(
                json.dumps(
                    {
                        "kind": "accepted_framework_network",
                        "schema_version": 1,
                        "status": "complete",
                    }
                )
            )
            with self.assertRaisesRegex(ValueError, "Legacy package"):
                verify(root)


if __name__ == "__main__":
    unittest.main()
