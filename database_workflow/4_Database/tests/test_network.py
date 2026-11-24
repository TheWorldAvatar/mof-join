"""Exercise graph assembly, fresh structure comparisons and cache integrity."""

import gzip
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
sys.path[:0] = [str(BASE / "3_Analysis_and_Linking"), str(BASE / "4_Database")]
import analyze
from linking.network import identity
from support.project import digest
from test_analysis import fixture, rows

CIF = """data_example
_cell_length_a {a}
_cell_length_b {b}
_cell_length_c {c}
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_symmetry_space_group_name_H-M 'P 1'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
C1 C 0.1 0.2 0.3 1
Zn1 Zn 0.6 0.7 0.8 1
"""


def sources(root):
    """Build source rows and distinct CIF files with equal and scaled coordinates."""
    output = []
    for name, scale in (("a", 1), ("b", 1), ("c", 1.05)):
        cif = root / (name + ".cif")
        cif.write_text(
            CIF.format(a=10 * scale, b=11 * scale, c=12 * scale) + "# " + name + "\n"
        )
        identifier = dict(scheme="source_name", value="example")
        output.append(
            fixture(
                root,
                name,
                [
                    dict(
                        kind="interpreted_record",
                        record_id="record",
                        identifiers=[
                            identifier,
                            dict(scheme="csd_refcode", value="ABCDEF"),
                        ],
                        observations=[
                            dict(
                                property="density",
                                value=1.2,
                                unit="g/cm^3",
                                status="interpreted",
                                context={"method": "provider"},
                            )
                        ],
                    ),
                    dict(
                        kind="structure_reference",
                        structure_id="structure",
                        identifiers=[identifier],
                        artifact=cif.name,
                        locator=cif.name,
                        sha256=digest(cif),
                        format=".cif",
                    ),
                ],
            )
        )
    return output


class NetworkTests(unittest.TestCase):
    """Scientific outcomes are produced before database loading."""

    def test_coordinate_memo_retains_all_source_pair_evidence(self):
        """Repeated coordinates save work without removing records or links."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            inputs = []
            for number in range(6):
                name = "source" + str(number)
                cif = root / (name + ".cif")
                text = CIF.format(a=10, b=11, c=12)
                if number % 2:
                    text = text.replace("0.1 0.2", "0.35 0.2")
                    text = text.replace("0.6 0.7", "0.85 0.7")
                cif.write_text(text + "# " + name + "\n")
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
            result = analyze.run(
                inputs,
                root / "analysis",
                geometry="compare",
                source_roots={p.name: root for p in inputs},
            )
            counts = result["structural_analysis"]["counts"]
            self.assertGreater(counts.get("reused_coordinate_result", 0), 0)
            comparisons = rows(root / "analysis/comparisons.jsonl.gz")
            self.assertEqual(len(comparisons), 15)
            self.assertTrue(
                all(
                    r["result"]["relation"] == "coordinate_equivalent"
                    for r in comparisons
                )
            )
            for row in comparisons:
                body = {k: v for k, v in row.items() if k != "content_sha256"}
                self.assertEqual(row["content_sha256"], identity(body))

    def test_fresh_comparisons_and_hash_bound_reuse(self):
        """Distinguish coordinate equality from similarity and reuse exact results."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            inputs = sources(root)
            fresh = analyze.run(
                inputs,
                root / "fresh",
                geometry="compare",
                source_roots={p.name: root for p in inputs},
                timeout=10,
            )
            self.assertEqual(
                fresh["structural_analysis"]["counts"]["fresh_comparisons"], 3
            )
            edges = rows(root / "fresh/network/links.jsonl.gz")
            scientific = [e for e in edges if "result" in e["evidence"]]
            self.assertEqual(len(scientific), 3)
            self.assertEqual(
                sum(e["relation"] == "coordinate_equivalent" for e in scientific), 1
            )
            self.assertEqual(
                sum(e["relation"] == "geometric_similarity_only" for e in scientific), 2
            )
            properties = rows(root / "fresh/network/observations.jsonl.gz")
            self.assertEqual(len(properties), 3)
            self.assertTrue(
                all(
                    p["assignment_scope"] == "original_source_record"
                    for p in properties
                )
            )
            for path in root.glob("*.cif"):
                path.unlink()
            reused = analyze.run(
                inputs,
                root / "reuse",
                geometry="reuse",
                comparison_cache=root / "fresh/comparisons.jsonl.gz",
            )
            self.assertEqual(reused["structural_analysis"]["counts"], {"reused": 3})
            self.assertEqual(fresh["network"]["counts"], reused["network"]["counts"])

    def test_changed_source_bytes_are_rejected(self):
        """An interpretation checksum cannot authorize a modified CIF."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            inputs = sources(root)
            (root / "a.cif").write_text("changed")
            with self.assertRaisesRegex(ValueError, "bytes differ"):
                analyze.run(
                    inputs,
                    root / "out",
                    geometry="compare",
                    source_roots={p.name: root for p in inputs},
                )
            self.assertFalse((root / "out/network/manifest.json").exists())

    def test_changed_cached_evidence_is_rejected(self):
        """Cached results must carry their exact content checksum and policy."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            inputs = sources(root)
            analyze.run(
                inputs,
                root / "first",
                geometry="compare",
                source_roots={p.name: root for p in inputs},
                timeout=10,
            )
            cache = root / "first/comparisons.jsonl.gz"
            content = rows(cache)
            content[0]["result"]["relation"] = "falsified"
            with gzip.open(cache, "wt") as stream:
                for row in content:
                    stream.write(json.dumps(row) + "\n")
            with self.assertRaisesRegex(ValueError, "cache content checksum"):
                analyze.run(
                    inputs, root / "second", geometry="reuse", comparison_cache=cache
                )

    def test_database_loader_uses_only_the_completed_network(self):
        """Loading retains graph decisions and rejects changed table files."""
        spec = importlib.util.spec_from_file_location(
            "network_loader", BASE / "4_Database/loaders/network.py"
        )
        loader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loader)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            analyze.run(sources(root), root / "out")
            network = root / "out/network"
            manifest = loader.verify_bundle(network)
            self.assertEqual(loader.resolve_input(root / "out"), network)
            self.assertEqual(loader.resolve_input(network), network)
            sql = b"".join(loader.blocks(network, manifest)).decode()
            self.assertTrue(sql.startswith("BEGIN;"))
            self.assertIn("COMMIT;", sql)
            self.assertIn("COPY mofs_network.observations", sql)
            with gzip.open(network / "links.jsonl.gz", "at") as stream:
                stream.write("{}\n")
            with self.assertRaisesRegex(ValueError, "Changed network table"):
                loader.verify_bundle(network)

    def test_database_loader_rejects_failed_or_inconsistent_analysis(self):
        """A valid inner bundle cannot hide failure or mismatched outer provenance."""
        spec = importlib.util.spec_from_file_location(
            "network_loader", BASE / "4_Database/loaders/network.py"
        )
        loader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loader)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            analyze.run(sources(root), root / "out")
            failed = root / "out/FAILED.json"
            failed.write_text("{}\n")
            with self.assertRaisesRegex(ValueError, "failed run"):
                loader.resolve_input(root / "out")
            failed.unlink()
            path = root / "out/manifest.json"
            manifest = json.loads(path.read_text())
            manifest["network"]["tables"]["links"]["rows"] += 1
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "differs from"):
                loader.resolve_input(root / "out")
            manifest["status"] = "running"
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "incomplete"):
                loader.resolve_input(root / "out")

    def test_database_copy_batches_preserve_rows_and_transaction(self):
        """Batch boundaries neither lose rows nor change the atomic load."""
        spec = importlib.util.spec_from_file_location(
            "network_loader", BASE / "4_Database/loaders/network.py"
        )
        loader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loader)

        def copy_rows(sql):
            groups = []
            current = None
            for line in sql.splitlines():
                if line.startswith("COPY mofs_network."):
                    current = [line, []]
                elif line == r"\.":
                    groups.append(current)
                    current = None
                elif current is not None:
                    current[1].append(line)
            return groups

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            analyze.run(sources(root), root / "out")
            network = root / "out/network"
            manifest = loader.verify_bundle(network)
            normal = b"".join(loader.blocks(network, manifest)).decode()
            batched = b"".join(loader.blocks(network, manifest, 2)).decode()

            def flatten(sql):
                return [
                    (header, row) for header, group in copy_rows(sql) for row in group
                ]

            self.assertEqual(flatten(normal), flatten(batched))
            self.assertTrue(all(len(group) <= 2 for _, group in copy_rows(batched)))
            self.assertGreater(len(copy_rows(batched)), len(copy_rows(normal)))
            self.assertEqual(batched.count("BEGIN;"), 1)
            self.assertEqual(batched.count("COMMIT;"), 1)
            with self.assertRaisesRegex(ValueError, "positive"):
                list(loader.blocks(network, manifest, 0))

    def test_disorder_and_missing_geometry_are_not_accepted_matches(self):
        """A structure without a successful comparison retains an unresolved status."""
        from linking.decisions import structural_decision

        self.assertEqual(
            structural_decision({"status": "not_computed"})[1], "unresolved"
        )
        self.assertNotEqual(
            identity("record", "a", "v1", "1"), identity("structure", "a", "v1", "1")
        )

    def test_explicit_file_reference_is_not_a_material_identity(self):
        """Accept a unique local file reference, but not a name or ambiguous target."""
        from linking.decisions import reference_status

        target = dict(dataset="a", kind="structure", id="one")
        request = dict(
            source_dataset="a", relation="has_structure_file", targets=[target]
        )
        self.assertEqual(reference_status(request, target), "supported_reference")
        request["targets"].append(dict(target, id="two"))
        self.assertEqual(reference_status(request, target), "candidate")
        request.update(targets=[target], relation="constructed_using_template")
        self.assertEqual(reference_status(request, target), "candidate")

    def test_saved_evidence_keeps_its_original_model_scope(self):
        """Bind saved models to source bytes without equating newly parsed models."""
        from linking.network import assemble

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            inputs = sources(root)
            analyze.run(inputs, root / "out", build_network=False)
            cache = root / "saved.gz"
            with gzip.open(cache, "wt") as stream:
                for name in ("a", "b"):
                    stream.write(
                        json.dumps(
                            dict(
                                kind="structure",
                                representation_id=name,
                                source_sha256=digest(root / (name + ".cif")),
                                coordinate_sha256=name * 64,
                                hydrogen_policy="observed_sites",
                            )
                        )
                        + "\n"
                    )
                stream.write(
                    json.dumps(
                        dict(
                            kind="assertion",
                            left_representation="a",
                            right_representation="b",
                            relation="same_observed_element_coordinates",
                            status="supported",
                            assertion_id="example",
                        )
                    )
                    + "\n"
                )
            from linking.saved_comparisons import import_comparisons

            result = assemble(
                inputs,
                root / "out",
                extensions=[lambda network: import_comparisons(network, cache)],
            )
            self.assertEqual(result["counts"]["saved_comparisons_bound"], 1)
            entities = {
                r["id"]: r for r in rows(root / "out/network/entities.jsonl.gz")
            }
            supported = [
                r
                for r in rows(root / "out/network/links.jsonl.gz")
                if r["status"] == "supported"
            ]
            self.assertEqual(len(supported), 1)
            self.assertEqual(
                entities[supported[0]["source"]]["kind"], "saved_representation"
            )
            self.assertFalse(
                entities[supported[0]["source"]]["payload"][
                    "coordinate_payload_in_bundle"
                ]
            )


if __name__ == "__main__":
    unittest.main()
