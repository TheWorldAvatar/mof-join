"""Check fragment/topology meaning, process limits and feature reuse boundaries."""

import gzip
import json
import sys
import tempfile
import time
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
sys.path[:0] = [str(BASE / "3_Analysis_and_Linking"), str(BASE / "4_Database")]
import analyze
from linking.network import identity
from structure_descriptors.crystalnets import signatures
from structure_descriptors.fragments import parse
from structure_descriptors.process import execute
from structure_descriptors.runner import settings
from test_analysis import rows
from test_network import sources


def configuration(root, limit=10):
    """Supply a deterministic external fragment tool for integration tests."""
    executable = root / "fragment_tool"
    executable.write_text(
        "#!/bin/sh\nprintf '# Nodes:\\n[Zn]\\n# Linkers:\\nCC\\n"
        "# Found 1 simplified net(s)\\n'\n"
    )
    executable.chmod(0o755)
    config = dict(
        schema_version=1,
        fragments=dict(
            mode="compute",
            executable=str(executable),
            max_structures=limit,
        ),
    )
    path = root / "features.yaml"
    path.write_text(yaml.safe_dump(config))
    return path, config


def topology(component=1, genome="3 canonical", error="", method="SingleNodes"):
    """Build one periodic component without depending on a named RCSR topology."""
    return dict(
        component=component,
        clustering=method,
        dimension=3,
        genome=genome,
        error=error,
        name=None,
    )


class FeatureTests(unittest.TestCase):
    """A returned description remains weaker than structural identity."""

    def test_fragments_do_not_require_full_mofid_or_carbon_linkers(self):
        """Metal roles and unusual linkers survive without sanitization gates."""
        result = parse("# Nodes:\n[Cu][Cu]\n# Linkers:\n[O-][O-]\n")
        self.assertTrue(result["both_roles_returned"])
        self.assertTrue(result["signatures"])
        self.assertIsNone(result["atom_assignment_coverage"])
        self.assertFalse(result["multiplicities_known"])

    def test_incomplete_and_placeholder_fragments_cannot_supply_signature(self):
        """Partial chemical information is preserved without pretending completeness."""
        for text in (
            "# Nodes:\n*\n# Linkers:\nCC\n",
            "# Nodes:\n[Zn]\n# Linkers:\n",
            "# Nodes:\n[Zn]\n# Linkers:\nCC\n*\n",
        ):
            self.assertEqual(parse(text)["signatures"], {})
        with self.assertRaises(ValueError):
            parse("unexpected output")

    def test_topology_needs_every_component_and_preserves_multiplicity(self):
        """One valid component cannot hide an absent or failed second component."""
        result = dict(status="completed", components=2, results=[topology()])
        self.assertEqual(signatures(result), {})
        result["results"].append(topology(2))
        complete = signatures(result)
        self.assertTrue(complete)
        single = signatures(
            dict(status="completed", components=1, results=[topology()])
        )
        self.assertNotEqual(single, complete)
        result["results"][1]["error"] = "failed"
        self.assertEqual(signatures(result), {})

    def test_topology_methods_are_independent(self):
        """A failed method does not invalidate a complete, different method."""
        result = dict(
            status="completed",
            components=1,
            results=[
                topology(error="failed"),
                topology(method="AllNodes"),
            ],
        )
        self.assertEqual(set(signatures(result)), {"AllNodes"})

    def test_fresh_network_and_reuse(self):
        """Computed fragments enter the network; unchanged cache avoids execution."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inputs = sources(root)
            path, config = configuration(root)
            roots = {p.name: root for p in inputs}
            fresh = analyze.run(
                inputs, root / "fresh", features_config=path, source_roots=roots
            )
            self.assertEqual(
                fresh["structural_analysis"]["features"]["counts"][
                    "fragments:computed"
                ],
                3,
            )
            entities = rows(root / "fresh/network/entities.jsonl.gz")
            self.assertEqual(sum(e["kind"] == "chemical_fragment" for e in entities), 2)
            edges = rows(root / "fresh/network/links.jsonl.gz")
            shared = [e for e in edges if e["relation"] == "has_feature_signature"]
            self.assertEqual(len(shared), 3)
            self.assertTrue(all(e["status"] == "candidate" for e in shared))
            self.assertTrue(all(not e["property_transfer"] for e in edges))
            config["fragments"].update(
                mode="reuse", cache=str(root / "fresh/features.jsonl.gz")
            )
            path.write_text(yaml.safe_dump(config))
            with patch(
                "structure_descriptors.fragments.compute", side_effect=AssertionError()
            ):
                reused = analyze.run(
                    inputs, root / "reuse", features_config=path, source_roots=roots
                )
            self.assertEqual(
                reused["structural_analysis"]["features"]["counts"]["fragments:reused"],
                3,
            )

    def test_budget_and_changed_engine(self):
        """Deferred structures remain visible; changed binaries invalidate caches."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inputs = sources(root)
            path, config = configuration(root, limit=1)
            roots = {p.name: root for p in inputs}
            result = analyze.run(
                inputs, root / "fresh", features_config=path, source_roots=roots
            )
            counts = result["structural_analysis"]["features"]["counts"]
            self.assertEqual(counts["fragments:budget_deferred"], 2)
            config["fragments"].update(
                mode="reuse", cache=str(root / "fresh/features.jsonl.gz")
            )
            path.write_text(yaml.safe_dump(config))
            executable = Path(config["fragments"]["executable"])
            executable.write_text(executable.read_text() + "# changed\n")
            with self.assertRaisesRegex(ValueError, "different tools"):
                analyze.run(
                    inputs, root / "reuse", features_config=path, source_roots=roots
                )

    def test_cache_corruption_and_source_binding(self):
        """Tampering fails; a valid row for different input bytes is a cache miss."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inputs = sources(root)
            path, config = configuration(root)
            roots = {p.name: root for p in inputs}
            analyze.run(
                inputs, root / "fresh", features_config=path, source_roots=roots
            )
            cache = root / "cache.jsonl.gz"
            records = rows(root / "fresh/features.jsonl.gz")
            for row in records:
                row["source_sha256"] = "0" * 64
            with gzip.open(cache, "wt") as stream:
                for row in records:
                    stream.write(json.dumps(row) + "\n")
            config["fragments"].update(mode="reuse", cache=str(cache))
            path.write_text(yaml.safe_dump(config))
            with self.assertRaisesRegex(ValueError, "checksum"):
                analyze.run(
                    inputs, root / "bad", features_config=path, source_roots=roots
                )
            # One internally consistent cache row, but for unrelated source bytes.
            row = records[0]
            row["content_sha256"] = identity(
                {k: v for k, v in row.items() if k != "content_sha256"}
            )
            with gzip.open(cache, "wt") as stream:
                stream.write(json.dumps(row) + "\n")
            result = analyze.run(
                inputs, root / "missing", features_config=path, source_roots=roots
            )
            self.assertEqual(
                result["structural_analysis"]["features"]["counts"][
                    "fragments:cache_miss"
                ],
                3,
            )

    def test_feature_candidates_precede_formula_fallback(self):
        """Shared fragment types nominate pairs but never decide their outcome."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inputs = sources(root)
            # Remove global refcodes so the feature evidence is the first route.
            for source in inputs:
                records = rows(source / "interpreted.jsonl.gz")
                for row in records:
                    row["identifiers"] = []
                from support.project import digest

                with gzip.open(source / "interpreted.jsonl.gz", "wt") as stream:
                    for row in records:
                        stream.write(json.dumps(row) + "\n")
                manifest = json.loads((source / "manifest.json").read_text())
                manifest["output_sha256"] = digest(source / "interpreted.jsonl.gz")
                (source / "manifest.json").write_text(json.dumps(manifest))
            path, _ = configuration(root)
            with patch(
                "geometry.compare.compare_payloads",
                return_value=dict(status="not_computed", relation="unresolved"),
            ):
                result = analyze.run(
                    inputs,
                    root / "fresh",
                    features_config=path,
                    source_roots={p.name: root for p in inputs},
                    geometry="compare",
                )
            selected = result["structural_analysis"]["selection"]
            self.assertEqual(selected["selected:fragments:metal_oxo_fragment_types"], 3)

    def test_external_timeout(self):
        """A stalled native decomposition is terminated and marked unresolved."""
        with tempfile.TemporaryDirectory() as temporary:
            started = time.monotonic()
            result = execute(
                [sys.executable, "-c", "import time; time.sleep(10)"],
                Path(temporary),
                0.1,
            )
            self.assertEqual(result["status"], "timeout")
            self.assertLess(time.monotonic() - started, 3)

    def test_unknown_settings_fail(self):
        """Misspelled options must not silently disable an intended calculation."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path, config = configuration(root)
            config["fragments"]["max_structure"] = 4
            path.write_text(yaml.safe_dump(config))
            with self.assertRaisesRegex(ValueError, "Unknown settings"):
                settings(path)


if __name__ == "__main__":
    unittest.main()
