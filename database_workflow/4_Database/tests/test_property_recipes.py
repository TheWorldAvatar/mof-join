"""Ensure recipe diagnostics never confuse absent provenance with calculations."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validation.property_recipes import probe


def example(payload, field="density", expected=1.25, **changes):
    """Construct a minimal source-value binding for adversarial recipe checks."""
    row = dict(
        payload_json=json.dumps(payload),
        headers_json="null",
        context_json="{}",
        value=expected,
        field=field,
        method="provider",
        source="example",
        unit="g/cm^3",
        raw_unit="g/cm^3",
    )
    row.update(changes)
    return probe(row)


class PropertyRecipeTests(unittest.TestCase):
    def test_added_is_not_evidence_of_a_calculation(self):
        row = example({}, field="@added")
        self.assertEqual(row["probe"], "requires_specific_reader")

    def test_explicit_calculation_can_use_cache(self):
        row = example({}, field="@added", method="stage07:CCDC validated ASU")
        self.assertEqual(row["probe"], "calculated_result_cache")

    def test_literal_dotted_key_precedes_nested_key(self):
        row = example({"info.density": 1.25, "info": {"density": 9}}, "info.density")
        self.assertEqual(row["probe"], "source_value_match")

    def test_duplicate_column_is_not_arbitrarily_chosen(self):
        row = example([1.25, 5], headers_json='["density","density"]')
        self.assertEqual(row["probe"], "requires_specific_reader")

    def test_explicit_conversion_and_mismatch(self):
        for value, status in [
            (293.15, "source_value_match"),
            (20, "field_found_transformation_needed"),
        ]:
            row = example(
                {"temperature": 20}, "temperature", value, unit="K", raw_unit="°C"
            )
            self.assertEqual(row["probe"], status)


if __name__ == "__main__":
    unittest.main()
