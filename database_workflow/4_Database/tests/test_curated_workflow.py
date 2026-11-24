"""Ensure release replay cannot silently become fresh grouping or graph loading."""

import contextlib
import io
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

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE))
from support.project import module

from workflow import main

loader = module("curated_loader_test", BASE / "4_Database/reconstruction/loader.py")


class CuratedWorkflowTests(unittest.TestCase):
    """The default command must preserve pinned inputs and scientific decisions."""

    def test_default_plan_builds_framework_release(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["plan"]), 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["mode"], "reconstruct")
        self.assertFalse(result["comparisons_repeated"])
        self.assertEqual(len(result["steps"]), 4)

    def test_replay_rejects_changed_scientific_inputs_before_connecting(self):
        for options in (
            ["--datasets", "csd"],
            ["--geometry", "compare"],
            ["--material-registry", "other.json"],
            ["--config", "/tmp/another-dataset.yaml"],
        ):
            with (
                self.subTest(options=options),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                with self.assertRaises(SystemExit):
                    main(
                        [
                            "run",
                            "--mode",
                            "revised",
                            "--dbname",
                            "test",
                            "--output",
                            "/tmp/new",
                        ]
                        + options
                    )

    def test_research_network_is_not_a_release_bundle(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "bundle.json"
            path.write_text(
                json.dumps(
                    {"status": "complete", "schema_version": 1, "kind": "network"}
                )
            )
            with patch.object(loader, "check_inputs") as check:
                with self.assertRaisesRegex(ValueError, "curated-release"):
                    loader.verify_bundle(path)
                check.assert_not_called()

    def test_modified_semantics_are_rejected(self):
        from reconstruction import curated_release, release_semantics

        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            inputs = {
                "release": "20261103-relationships-v1",
                "artifacts": loader.artifacts(),
            }
            semantics = release_semantics.prepare(inputs, output / "semantics")
            with patch(
                "reconstruction.release_evidence.audit", return_value={"passed": True}
            ):
                bundle = curated_release.prepare(inputs, semantics, output)
            bundle["semantic_rules"]["4_Database/reconstruction/repair_context.sql"] = (
                "changed"
            )
            path = output / "curated_bundle.json"
            path.write_text(json.dumps(bundle))
            with self.assertRaisesRegex(ValueError, "Semantic rule changed"):
                loader.verify_bundle(path)

    def test_saved_policy_preserves_primary_assignment_rules(self):
        policy = json.loads(
            (
                BASE / "4_Database/reconstruction/decisions/accepted_release.json"
            ).read_text()
        )
        self.assertIn(
            "metal and carbon", policy["structure_requirements"]["composition"]
        )
        self.assertIn(
            "no_periodic_component", policy["structure_requirements"]["dimensionality"]
        )
        self.assertIn("BEFORE", policy["observation_requirements"]["assignment"])
        self.assertIn("exclude", policy["observation_requirements"]["name_only"])


if __name__ == "__main__":
    unittest.main()
