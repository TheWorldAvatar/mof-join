"""Protect full-network proofs, fallback budgets and cache upgrade decisions."""

import copy
import gzip
import json
import subprocess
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

import numpy as np

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BASE / "4_Database"), str(BASE / "3_Analysis_and_Linking")]
from geometry import graph_search as search
from geometry.periodic_graph import compare_graphs_pruned
from linking.comparison_cache import allowed_policies, reusable_result
from linking.network import canonical, identity
from support.project import digest
from test_periodic_graph import fixture


def networks():
    """Decorate a periodic core, then change its cell basis and atom origins."""
    left = fixture()
    for parent in list(left):
        for _ in range(4):
            node = len(left)
            left.add_node(node, species="H", colour="pendantH")
            left.add_edge(parent, node, shift=(0, 0, 0), mask=7)
    right = left.copy()
    basis = np.array([[1, 1, 0], [0, 1, 0], [0, 0, -1]])
    gauges = {i: np.array([i, -2 * i, 3 * i]) for i in left}
    for i, j in right.edges:
        right.edges[i, j]["shift"] = tuple(
            np.array(left.edges[i, j]["shift"]) @ basis + gauges[j] - gauges[i]
        )
    return left, right


class GraphSearchTests(unittest.TestCase):
    def test_coordinate_memo_retains_the_original_reviewed_method(self):
        """A reused old calculation cannot acquire the new method's signature."""
        import analyze
        from linking.structural import policy_signature
        from test_analysis import fixture, rows
        from test_network import CIF

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inputs = []
            for number in range(4):
                name = "source" + str(number)
                cif = root / (name + ".cif")
                cif.write_text(CIF.format(a=10, b=11, c=12) + "# " + name)
                inputs.append(
                    fixture(
                        root,
                        name,
                        [
                            dict(
                                kind="structure_reference",
                                structure_id="structure",
                                identifiers=[],
                                artifact=cif.name,
                                locator=cif.name,
                                sha256=digest(cif),
                                format=".cif",
                            )
                        ],
                    )
                )
            analyze.run(
                inputs,
                root / "fresh",
                geometry="compare",
                source_roots={p.name: root for p in inputs},
            )
            old = rows(root / "fresh/comparisons.jsonl.gz")[0]
            old.pop("content_sha256")
            old["policy_signature"] = "reviewed_previous"
            old["content_sha256"] = identity(old)
            cache = root / "partial.jsonl.gz"
            with gzip.open(cache, "wt") as stream:
                stream.write(canonical(old) + "\n")
            report = root / "validation.json"
            report.write_text(json.dumps(dict(lost_supported_matches=0)))
            review = root / "review.json"
            review.write_text(
                json.dumps(
                    dict(
                        schema_version=2,
                        current_policy=policy_signature(),
                        previous_policies=["reviewed_previous"],
                        cache_sha256=digest(cache),
                        reason="provenance test",
                        validation=[dict(file=report.name, sha256=digest(report))],
                    )
                )
            )
            result = analyze.run(
                inputs,
                root / "resumed",
                geometry="compare",
                preparation_cache=root / "fresh",
                comparison_cache=cache,
                comparison_compatibility=review,
            )
            self.assertGreater(
                result["structural_analysis"]["counts"].get(
                    "reused_coordinate_result", 0
                ),
                0,
            )
            saved = rows(root / "resumed/comparisons.jsonl.gz")
            self.assertGreater(
                sum(r["policy_signature"] == "reviewed_previous" for r in saved), 1
            )

    def test_fast_match_certifies_full_network_without_fallback(self):
        left, right = networks()
        original = copy.deepcopy(list(right.edges(data=True)))
        with (
            patch.object(search, "graph", side_effect=[left, right]),
            patch.object(search, "compare_graphs_fast", side_effect=AssertionError),
        ):
            result = search.compare_payload_graphs(b"left", b"right", 30)
        self.assertTrue(result["fast_path"]["certified_match"])
        self.assertFalse(result["fast_path"]["fallback"])
        self.assertEqual(result["proof"]["edges_verified"], left.number_of_edges())
        self.assertTrue(search.check_certificate(left, right, result))
        self.assertEqual(list(right.edges(data=True)), original)

    def test_fast_failure_does_not_shorten_fallback_budget(self):
        left, right = networks()
        negative = dict(status="mapping_limit", match=False)
        with (
            patch.object(search, "graph", side_effect=[left, right]),
            patch.object(search, "compare_graphs_pruned", return_value=negative),
            patch.object(search, "compare_graphs_fast", return_value=negative),
            patch.object(search.time, "monotonic", side_effect=[10, 10.1, 10.1, 10.3]),
            patch.object(search, "bounded", side_effect=lambda _, f: f()) as budgets,
        ):
            result = search.compare_payload_graphs(b"left", b"right", 30)
        self.assertTrue(result["fast_path"]["fallback"])
        self.assertFalse(result["match"])
        self.assertAlmostEqual(budgets.call_args_list[-1].args[0], 29.9)
        self.assertEqual(budgets.call_args_list[1].args[0], 0.2)

    def test_bad_fast_proof_and_timeout_both_fall_back(self):
        left, right = networks()
        bad = compare_graphs_pruned(left, right)
        bad["proof"]["mapping"][0] = bad["proof"]["mapping"][1]
        for effect in (TimeoutError("fast timeout"), bad):
            with self.subTest(effect=type(effect).__name__):
                with (
                    patch.object(search, "graph", side_effect=[left, right]),
                    patch.object(search, "compare_graphs_pruned", side_effect=[effect]),
                    patch.object(
                        search,
                        "compare_graphs_fast",
                        return_value=dict(
                            status="no_periodic_isomorphism_found", match=False
                        ),
                    ) as fallback,
                ):
                    result = search.compare_payload_graphs(b"left", b"right", 30)
                fallback.assert_called_once()
                self.assertTrue(result["fast_path"]["fallback"])
                self.assertFalse(result["match"])

    def test_changed_chemistry_bonds_and_winding_are_not_accepted(self):
        original, _ = networks()
        variants = []
        changed = original.copy()
        changed.nodes[0]["species"] = "different"
        variants.append(changed)
        changed = original.copy()
        changed.edges[0, 1]["mask"] = 6
        variants.append(changed)
        changed = original.copy()
        changed.edges[2, 3]["shift"] = (1, 0, 0)
        variants.append(changed)
        changed = original.copy()
        for i, j in changed.edges:
            x, y, z = changed.edges[i, j]["shift"]
            changed.edges[i, j]["shift"] = (2 * x, y, z)
        variants.append(changed)
        for changed in variants:
            self.assertFalse(compare_graphs_pruned(original, changed)["match"])

    def test_certificate_checks_are_active_under_python_optimization(self):
        code = """import sys
sys.path[:0] = sys.argv[1:]
from test_graph_search import networks
from geometry.graph_search import check_certificate
from geometry.periodic_graph import compare_graphs_pruned
a,b=networks();r=compare_graphs_pruned(a,b)
r['proof']['mapping'][0]=r['proof']['mapping'][1]
try: check_certificate(a,b,r)
except ValueError: pass
else: raise RuntimeError('Invalid proof accepted')
"""
        subprocess.run(
            [
                sys.executable,
                "-O",
                "-c",
                code,
                str(BASE / "4_Database/tests"),
                str(BASE / "4_Database"),
                str(BASE / "3_Analysis_and_Linking"),
            ],
            check=True,
        )

    def test_mapping_limits_are_retried_but_supported_evidence_survives(self):
        result = dict(
            status="completed",
            same_reduced_species_composition=True,
            periodic_graph=dict(status="mapping_limit", match=False),
        )
        self.assertFalse(reusable_result(result))
        result["periodic_graph"]["status"] = "no_periodic_isomorphism_found"
        self.assertTrue(reusable_result(result))
        result.update(
            status="incomplete", periodic_graph=dict(status="verified", match=True)
        )
        self.assertTrue(reusable_result(result))
        result["periodic_graph"] = dict(status="timeout", match=False)
        self.assertFalse(reusable_result(result))

    def test_mixed_historical_policies_need_an_explicit_review(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cache, report, review = (
                root / name for name in ("cache", "report", "review")
            )
            cache.write_text("cache")
            report.write_text(json.dumps(dict(lost_supported_matches=0)))
            document = dict(
                schema_version=2,
                current_policy="current",
                previous_policies=["first", "second"],
                cache_sha256=digest(cache),
                reason="validated implementations",
                validation=[dict(file=report.name, sha256=digest(report))],
            )
            review.write_text(json.dumps(document))
            self.assertEqual(
                allowed_policies(cache, "current", review),
                {"first", "second", "current"},
            )
            document["previous_policies"] = []
            review.write_text(json.dumps(document))
            with self.assertRaisesRegex(ValueError, "previous policy"):
                allowed_policies(cache, "current", review)


if __name__ == "__main__":
    unittest.main()
