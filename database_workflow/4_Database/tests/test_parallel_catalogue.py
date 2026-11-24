"""Compare serial/parallel science and exercise structure-backed assignments."""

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
sys.path[:0] = [str(BASE / "3_Analysis_and_Linking"), str(BASE / "4_Database")]
import analyze
from geometry.compare import compare_payloads
from geometry.fast_coordinates import fingerprint
from linking.catalogue import allocate
from support.project import digest
from test_analysis import fixture, rows
from test_features import configuration
from test_network import CIF, sources


def scientific_result(value):
    """Ignore measured execution time when comparing deterministic evidence."""
    if isinstance(value, dict):
        return {
            k: scientific_result(v)
            for k, v in value.items()
            if k not in {"elapsed_seconds", "seconds", "content_sha256"}
        }
    if isinstance(value, list):
        return [scientific_result(v) for v in value]
    return value


class ParallelCatalogueTests(unittest.TestCase):
    """Different worker schedules must not alter grouping or evidence outcomes."""

    def test_missing_hydrogen_is_qualified_not_a_missing_heavy_structure(self):
        """Recover observed atoms, but never silently drop unlocated heavy atoms."""
        cif = CIF.format(a=10, b=11, c=12)
        result = fingerprint((cif + "H1 H ? ? ? 1\n").encode())
        self.assertEqual(result["status"], "ordered_expanded")
        self.assertEqual(result["hydrogen_policy"], "missing_H_not_generated")
        compared = compare_payloads(result["payload"], result["payload"])
        self.assertTrue(compared["partial_hydrogen"])
        self.assertEqual(compared["relation"], "observed_sites_coordinate_equivalent")
        heavy = fingerprint((cif + "N1 N ? ? ? 1\n").encode())
        self.assertNotEqual(heavy["status"], "ordered_expanded")

    def test_parallel_matches_serial_and_reuses_ids(self):
        """Run real parsers/matchers, external fragment processes and catalogue."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inputs = sources(root)
            config, _ = configuration(root)
            roots = {p.name: root for p in inputs}
            for workers, name in ((1, "serial"), (2, "parallel")):
                analyze.run(
                    inputs,
                    root / name,
                    geometry="compare",
                    workers=workers,
                    catalogue=True,
                    features_config=config,
                    source_roots=roots,
                )
            for file in ("comparisons.jsonl.gz", "features.jsonl.gz"):
                a = sorted(
                    json.dumps(scientific_result(r), sort_keys=True)
                    for r in rows(root / "serial" / file)
                )
                b = sorted(
                    json.dumps(scientific_result(r), sort_keys=True)
                    for r in rows(root / "parallel" / file)
                )
                self.assertEqual(a, b)
            registry = json.loads((root / "serial/framework_registry.json").read_text())
            self.assertEqual(len(registry["identifiers"]), 1)
            nodes = rows(root / "parallel/network/entities.jsonl.gz")
            self.assertEqual(sum(n["kind"] == "framework" for n in nodes), 1)
            edges = rows(root / "parallel/network/links.jsonl.gz")
            self.assertEqual(
                sum(e["relation"] == "assigned_to_framework" for e in edges), 3
            )
            old = allocate(["csd:ABCDEF"], root / "serial/framework_registry.json")
            extended = allocate(
                ["csd:ABCDEF", "csd:NEWREF"], root / "serial/framework_registry.json"
            )
            self.assertEqual(old["csd:ABCDEF"], extended["csd:ABCDEF"])
            self.assertNotEqual(extended["csd:ABCDEF"], extended["csd:NEWREF"])

    def test_ambiguous_names_and_component_properties_are_not_assigned(self):
        """A name cannot join distinct structures or turn a linker into a MOF."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inputs = sources(root)
            for source, metal, refcode in zip(
                inputs, ("Zn", "Cu", "Fe"), ("ABCDEF", "XYZABC", "LLLDDD")
            ):
                cif = root / (source.name + ".cif")
                cif.write_text(cif.read_text().replace("Zn", metal))
                content = rows(source / "interpreted.jsonl.gz")
                for row in content:
                    if row["kind"] == "structure_reference":
                        row["sha256"] = digest(cif)
                    else:
                        row["identifiers"] = [
                            dict(scheme="source_name", value="example"),
                            dict(scheme="csd_refcode", value=refcode),
                            dict(scheme="material_name", value="common-name"),
                        ]
                with gzip.open(source / "interpreted.jsonl.gz", "wt") as stream:
                    for row in content:
                        stream.write(json.dumps(row) + "\n")
                manifest = json.loads((source / "manifest.json").read_text())
                manifest["output_sha256"] = digest(source / "interpreted.jsonl.gz")
                (source / "manifest.json").write_text(json.dumps(manifest))
            inputs.append(
                fixture(
                    root,
                    "unlinked",
                    [
                        dict(
                            kind="interpreted_record",
                            record_id="ambiguous",
                            identifiers=[
                                dict(scheme="material_name", value="common-name")
                            ],
                        ),
                        dict(
                            kind="interpreted_record",
                            record_id="linker",
                            record_type="component_property_record",
                            identifiers=[dict(scheme="csd_refcode", value="ABCDEF")],
                        ),
                    ],
                )
            )
            result = analyze.run(
                inputs,
                root / "run",
                catalogue=True,
                source_roots={p.name: root for p in inputs},
            )
            summary = result["network"]["framework_grouping"]
            self.assertEqual(summary["frameworks"], 3)
            self.assertEqual(summary["assigned_records"], 3)
            self.assertEqual(summary["unassigned_records"], 2)

    def test_inventory_counts_candidates_without_running_comparisons(self):
        """A planning run reports workload, not an invented geometry-match count."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inputs = sources(root)
            result = analyze.run(
                inputs,
                root / "run",
                geometry="inventory",
                workers=2,
                catalogue=True,
                source_roots={p.name: root for p in inputs},
            )
            science = result["structural_analysis"]
            self.assertEqual(science["fresh_comparisons"], 0)
            self.assertEqual(science["census"]["composition_candidate_pairs"], 3)
            self.assertFalse((root / "run/comparisons.jsonl.gz").exists())

    def test_global_feature_budget_is_not_multiplied_by_workers(self):
        """A three-worker run still honors a global one-calculation limit."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inputs = sources(root)
            config, _ = configuration(root, limit=1)
            result = analyze.run(
                inputs,
                root / "run",
                workers=3,
                features_config=config,
                source_roots={p.name: root for p in inputs},
            )
            counts = result["structural_analysis"]["features"]["counts"]
            self.assertEqual(counts["fragments:computed"], 1)
            self.assertEqual(counts["fragments:budget_deferred"], 2)


if __name__ == "__main__":
    unittest.main()
