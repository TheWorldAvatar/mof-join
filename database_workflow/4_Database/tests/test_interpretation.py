"""Check interpretation boundaries, unit evidence and extraction provenance."""

import gzip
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
sys.path[:0] = [str(BASE / "1_Extraction"), str(BASE / "2_Interpretation")]
from adapters.output import Sink
from interpretation.common import decode, file_hash, number
from interpretation.datasets.core2019 import rules as core2019
from interpretation.datasets.park import rules as park
from interpretation.registry import resolve
from interpretation.runner import run


class InterpretationTests(unittest.TestCase):
    """Source rules must not silently invent units, assignments or identifiers."""

    def setUp(self):
        """Create a disposable directory and representative table metadata."""
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.table = {"role": "primary", "locator": "ASR_20241119.csv"}

    def tearDown(self):
        """Remove generated extraction and interpretation fixtures."""
        self.tmp.cleanup()

    def extraction(self, dataset, payload, headers=None):
        """Write a real extraction event stream for end-to-end interpretation tests."""
        folder = self.root / "input"
        folder.mkdir()
        file = folder / "records.jsonl.gz"
        sink = Sink({"id": dataset, "version": "test"}, file)
        sink.start({"file": "sample.json", "bytes": 1, "sha256": "input-hash"})
        sink.table("sample.json", "object", [payload], headers, "primary")
        sink.close()
        manifest = dict(
            status="complete",
            schema_version=1,
            dataset=dataset,
            version="test",
            audit_only=False,
            event_file_sha256=file_hash(file),
            **sink.summary(),
        )
        (folder / "manifest.json").write_text(json.dumps(manifest))
        return folder

    def test_unknown_source_remains_uninterpreted(self):
        """Familiar-looking field names must not trigger generic scientific guesses."""
        name, adapter = resolve("unknown")
        output = adapter.interpret({"density": 12, "name": "ABCDEF"}, self.table)
        self.assertEqual(name, "generic")
        self.assertEqual(output["identifiers"], [])
        self.assertEqual(output["observations"], [])

    def test_unknown_explicit_adapter_fails(self):
        """Reject misspelled adapter selections rather than silently falling back."""
        with self.assertRaises(ValueError):
            resolve("park", "prka")

    def test_park_temperature_is_a_procedure_observation(self):
        """Convert only a known source unit and preserve the raw condition."""
        raw = {"Value": "80", "Unit": "°C1.0"}
        obs = park.condition("temperature", raw)
        self.assertAlmostEqual(obs["value"], 353.15)
        self.assertEqual(obs["context"]["subject"], "procedure")
        self.assertEqual(obs["context"]["raw_condition"], raw)

    def test_unknown_units_are_not_normalized(self):
        """Preserve an unfamiliar unit while withholding a canonical value."""
        obs = park.condition("temperature", {"Value": 80, "Unit": "degrees"})
        self.assertEqual(obs["status"], "unresolved_unit")
        self.assertIsNone(obs["value"])
        self.assertIsNone(obs["unit"])

    def test_missing_conditions_do_not_become_zero(self):
        """Keep missing provider pairs unresolved, including null-list placeholders."""
        obs = park.condition("time", [None, None])
        self.assertEqual(obs["status"], "missing_or_non_numeric")
        self.assertIsNone(obs["value"])

    def test_invalid_temperature_and_yield_are_withheld(self):
        """Known units do not make impossible values valid observations."""
        for field, raw in [
            ("temperature", {"Value": -300, "Unit": "°C1.0"}),
            ("property.yield", {"Value": 120, "Unit": "%1.0"}),
        ]:
            self.assertEqual(park.condition(field, raw)["status"], "invalid_range")

    def test_publication_conflicts_are_preserved(self):
        """Two DOI claims remain separate and do not generate a structure link."""
        output = resolve("park")[1].interpret(
            {"doi": "10.a/1", "metadata": {"doi": "10.b/2"}}, {}
        )
        self.assertEqual(len(output["identifiers"]), 2)
        self.assertIn("conflicting_publication_doi_claims", output["issues"])
        self.assertEqual(output["relationships"], [])

    def test_density_needs_dimensional_evidence(self):
        """Require a consistent area ratio before interpreting the mislabeled field."""
        fields = {"cm3_g": "2", "ASA_m2_g": "100", "ASA_m2_cm3": "200"}
        obs = core2019.density(fields, {})
        self.assertEqual(obs["status"], "interpreted")
        self.assertEqual(obs["unit"], "g/cm^3")
        obs = core2019.density({"cm3_g": "2"}, {})
        self.assertEqual(obs["status"], "unresolved_density_unit")
        self.assertIsNone(obs["value"])

    def test_conflicting_density_ratios_are_not_cherry_picked(self):
        """A second testable ratio that disagrees must prevent interpretation."""
        fields = dict(
            cm3_g=2, ASA_m2_g=100, ASA_m2_cm3=200, NASA_m2_g=100, NASA_m2_cm3=500
        )
        self.assertEqual(
            core2019.density(fields, {})["status"], "density_dimension_conflict"
        )

    def test_refcode_is_only_a_candidate(self):
        """A refcode-looking filename must not imply external validation or identity."""
        out = resolve("core2019")[1].interpret(
            {"filename": "UFUNAK_clean_pacman"}, self.table
        )
        refs = [r for r in out["identifiers"] if r["scheme"] == "csd_refcode"]
        self.assertEqual(refs[0]["value"], "UFUNAK")
        self.assertEqual(refs[0]["status"], "candidate")
        self.assertEqual(out["relationships"], [])

    def test_duplicate_columns_do_not_silently_overwrite(self):
        """Report ambiguous column positions and leave them uninterpreted."""
        fields, available, issues = decode([1, 2, 3], ["density", "density", ""])
        self.assertNotIn("density", fields)
        self.assertEqual(len(available), 3)
        self.assertIn("ambiguous_column:density", issues)

    def test_nonfinite_and_boolean_values_are_rejected(self):
        """Numeric interpretation accepts finite scalar values only."""
        for value in (True, "nan", "inf", "100-200", [1, 2]):
            self.assertIsNone(number(value))

    def test_end_to_end_preserves_raw_reference_and_unmapped_fields(self):
        """Read actual extraction events and retain unresolved fields and source IDs."""
        folder = self.extraction(
            "park",
            {
                "name": "Product 2",
                "temperature": {"Value": 300, "Unit": "K"},
                "unknown_field": 123,
            },
        )
        before = file_hash(folder / "records.jsonl.gz")
        destination = self.root / "output"
        summary = run(folder, destination)
        with gzip.open(destination / "interpreted.jsonl.gz", "rt") as stream:
            event = json.loads(next(stream))
        self.assertEqual(summary["counts"]["records"], 1)
        self.assertEqual(event["observations"][0]["value"], 300)
        self.assertIn("unknown_field", event["unmapped_fields"])
        self.assertEqual(file_hash(folder / "records.jsonl.gz"), before)
        self.assertIn("content_sha256", event["source"])

    def test_generic_can_be_requested_for_known_sources(self):
        """Skipping source interpretation must remain an explicit supported option."""
        folder = self.extraction("park", {"name": "Product", "temperature": 12})
        summary = run(folder, self.root / "output", "generic")
        self.assertEqual(summary["counts"]["observations"], 0)

    def test_changed_input_and_existing_output_are_refused(self):
        """Do not process altered inputs or overwrite a completed interpretation."""
        folder = self.extraction("park", {"name": "Product"})
        destination = self.root / "output"
        run(folder, destination)
        with self.assertRaises(ValueError):
            run(folder, destination)
        (folder / "records.jsonl.gz").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "checksum"):
            run(folder, self.root / "second")

    def test_audit_only_input_is_refused(self):
        """A checksum-only extraction cannot substitute for raw records."""
        folder = self.extraction("park", {"name": "Product"})
        p = folder / "manifest.json"
        manifest = json.loads(p.read_text())
        manifest["audit_only"] = True
        p.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "Audit-only"):
            run(folder, self.root / "output")


if __name__ == "__main__":
    unittest.main()
