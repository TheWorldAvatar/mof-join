"""Check mandatory source meaning and optional relationship enrichment."""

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
from unittest.mock import patch

import yaml

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BASE / "1_Extraction"), str(BASE / "2_Interpretation")]
from adapters.config import load as load_datasets
from adapters.output import Sink
from interpretation.common import file_hash
from interpretation.mapping import DATASETS, FieldMapping, validate
from interpretation.registry import resolve
from interpretation.runner import run


class FieldMappingTests(unittest.TestCase):
    """Basic field meanings must work without writing a dataset-specific module."""

    def setUp(self):
        """Prepare a small explicit schema and a disposable source directory."""
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.document = dict(
            schema_version=1,
            dataset="example",
            version=1,
            identifiers=[dict(field="REFCODE", scheme="csd_refcode")],
            structures=[dict(field="cif_file")],
            properties=[
                dict(
                    field="rho",
                    property="crystal_density",
                    source_unit="kg/m^3",
                    unit="g/cm^3",
                    factor=0.001,
                    offset=0,
                    minimum=0,
                )
            ],
        )
        self.mapping = self.root / "fields.yaml"
        self.mapping.write_text(yaml.safe_dump(self.document))
        self.table = dict(locator="properties.csv", role="primary")

    def tearDown(self):
        """Remove generated mapping and extraction fixtures."""
        self.tmp.cleanup()

    def test_simple_source_needs_no_python_module(self):
        """Refcode, structure and density are interpreted directly from definitions."""
        key, adapter = resolve("example", mapping_path=self.mapping, enrichment=False)
        out = adapter.interpret(
            dict(REFCODE="ABCDEF01", cif_file="folder/model.cif", rho=1200), self.table
        )
        self.assertEqual(key, "example")
        self.assertIsNone(adapter.source)
        self.assertEqual(out["identifiers"][0]["value"], "ABCDEF01")
        self.assertEqual(out["observations"][0]["value"], 1.2)
        self.assertEqual(out["observations"][0]["raw_value"], 1200)
        self.assertEqual(out["relationships"][0]["relation"], "has_structure_file")
        self.assertEqual(out["relationships"][0]["target"]["value"], "model")
        self.assertFalse(out["relationships"][0]["automatic_merge"])

    def test_enrichment_off_preserves_required_unit_checks(self):
        """Disabling ARC ancestry must not remove adsorption interpretation."""
        fields = {
            "filename": "DB0-model_repeat.cif",
            "T/K": 298,
            "p/bar": 1,
            "p(g0)": 1,
            "mmol/g": 2,
        }
        table = dict(self.table, locator="methane.csv")
        full = resolve("arc")[1].interpret(fields, table)
        basic = resolve("arc", enrichment=False)[1].interpret(fields, table)
        self.assertEqual(full["observations"], basic["observations"])
        self.assertEqual(full["identifiers"], basic["identifiers"])
        self.assertTrue(full["relationships"])
        self.assertFalse(basic["relationships"])

    def test_known_density_error_cannot_be_disabled(self):
        """Disabling ancestry enrichment cannot turn volume into accepted density."""
        fields = {
            "CoRE_name": "ABCDEF_clean",
            "rho": 1000,
            "POAV": 500,
            "POAV_vol_frac": 0.5,
            "VSA": 200,
            "GSA": 100,
        }
        out = resolve("mofsimplify", enrichment=False)[1].interpret(fields, self.table)
        self.assertIsNone(out["observations"][0]["value"])
        self.assertEqual(
            out["observations"][0]["status"], "density_field_contains_volume_evidence"
        )
        self.assertFalse(out["relationships"])

    def test_curve_subject_is_required_not_optional_enrichment(self):
        """A curve keeps its measurement subject when cross-source clues are off."""
        fields = {"adsorbent": {"hashkey": "adsorbent-1"}, "isotherm_data": []}
        out = resolve("nist", enrichment=False)[1].interpret(fields, self.table)
        self.assertEqual(out["relationships"][0]["relation"], "measured_for_adsorbent")

    def test_missing_units_and_implicit_conversions_fail(self):
        """Numbers cannot become a standardized property without explicit dimensions."""
        for key in ("unit", "factor"):
            doc = json.loads(json.dumps(self.document))
            del doc["properties"][0][key]
            with self.assertRaises(ValueError):
                validate(doc)
        self.document["properties"][0]["factor"] = float("inf")
        with self.assertRaisesRegex(ValueError, "finite"):
            validate(self.document)

    def test_duplicate_yaml_keys_and_wrong_dataset_fail(self):
        """Reject ambiguous settings and accidental cross-dataset mapping reuse."""
        self.mapping.write_text("dataset: example\ndataset: other\n")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            FieldMapping(self.mapping)
        self.mapping.write_text(yaml.safe_dump(self.document))
        with self.assertRaisesRegex(ValueError, "does not match"):
            resolve("other", mapping_path=self.mapping)

    def test_unknown_source_is_explicitly_unresolved(self):
        """An unconfigured field must not acquire meaning from a familiar name."""
        key, adapter = resolve("unmapped_source")
        out = adapter.interpret({"density": 42}, self.table)
        self.assertEqual(key, "generic")
        self.assertFalse(out["observations"])
        self.assertIn("no_dataset_interpretation_rules", out["issues"])

    def extraction(self):
        """Create a real extraction stream to test configuration and provenance."""
        folder = self.root / "extraction"
        folder.mkdir()
        path = folder / "records.jsonl.gz"
        sink = Sink({"id": "example", "version": "test"}, path)
        sink.start({"file": "source.csv", "bytes": 1, "sha256": "source-hash"})
        sink.table(
            "source.csv",
            "object",
            [{"REFCODE": "ABCDEF01", "rho": 1200, "extra": "unmapped"}],
            None,
            "primary",
        )
        sink.close()
        manifest = dict(
            status="complete",
            schema_version=1,
            dataset="example",
            version="test",
            audit_only=False,
            event_file_sha256=file_hash(path),
            **sink.summary(),
        )
        (folder / "manifest.json").write_text(json.dumps(manifest))
        return folder

    def test_run_records_mapping_and_enrichment_selection(self):
        """The output records exact mapping bytes, field evidence and chosen mode."""
        extraction = self.extraction()
        manifest = run(
            extraction, self.root / "out", mapping_path=self.mapping, enrichment=False
        )
        self.assertEqual(manifest["field_mapping"]["sha256"], file_hash(self.mapping))
        self.assertFalse(manifest["enrichment_enabled"])
        self.assertTrue(manifest["field_definitions_available"])
        with gzip.open(self.root / "out/interpreted.jsonl.gz", "rt") as stream:
            row = json.loads(next(stream))
        self.assertEqual(row["observations"][0]["value"], 1.2)
        self.assertIn("extra", row["unmapped_fields"])
        self.assertEqual(row["observations"][0]["source_record_id"], row["record_id"])

    def test_changed_mapping_is_refused_during_run(self):
        """A mid-run definition edit must never produce a completed manifest."""
        extraction = self.extraction()
        from interpretation.runner import stream_events

        def change(*args, **kwargs):
            """Change configuration after processing to exercise the final check."""
            result = stream_events(*args, **kwargs)
            self.mapping.write_text(self.mapping.read_text() + "\n# changed\n")
            return result

        with patch("interpretation.runner.stream_events", side_effect=change):
            with self.assertRaisesRegex(ValueError, "mapping changed"):
                run(extraction, self.root / "out", mapping_path=self.mapping)
        self.assertFalse((self.root / "out/manifest.json").exists())

    def test_custom_mapping_cannot_bypass_known_density_checks(self):
        """A second basic definition must not coexist with a guarded source field."""
        doc = dict(
            schema_version=1,
            dataset="mofsimplify",
            version=1,
            properties=[dict(field="rho", property="crystal_density", unit="g/cm^3")],
        )
        self.mapping.write_text(yaml.safe_dump(doc))
        adapter = resolve("mofsimplify", mapping_path=self.mapping, enrichment=False)[1]
        with self.assertRaisesRegex(ValueError, "both YAML and complex"):
            adapter.interpret({"rho": 1000}, self.table)

    def test_dataset_yaml_accepts_interpretation_settings(self):
        """The unified workflow receives the same mapping and enrichment choices."""
        (self.root / "input.csv").write_text("REFCODE,rho\nABCDEF,1200\n")
        entry = dict(
            id="example",
            version="test",
            adapter="generic",
            verify="record",
            files=["input.csv"],
            interpretation=dict(mapping="fields.yaml", enrichment=False),
        )
        path = self.root / "datasets.yaml"
        path.write_text(
            yaml.safe_dump(dict(schema_version=1, root=".", datasets=[entry]))
        )
        dataset = load_datasets(path)[0]
        self.assertFalse(dataset["interpretation"]["enrichment"])
        entry["interpretation"]["enrichment"] = "false"
        path.write_text(
            yaml.safe_dump(dict(schema_version=1, root=".", datasets=[entry]))
        )
        with self.assertRaisesRegex(ValueError, "true or false"):
            load_datasets(path)

    def test_all_builtin_definitions_validate(self):
        """Every checked-in mapping can be loaded with explicit units and selectors."""
        for path in DATASETS.glob("*/fields.yaml"):
            self.assertEqual(FieldMapping(path).dataset, path.parent.name)


if __name__ == "__main__":
    unittest.main()
