"""Ensure numerical corrections cannot silently bind to changed structural evidence."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "4_Database"))
from reconstruction.reviewed import evidence_id, load_arc_corrections


class ReviewedBindingsTests(unittest.TestCase):
    def fixture(self, root):
        body = dict(relation="same_observed_atomic_coordinates", evidence={"name": "x"})
        key = evidence_id(body)
        evidence = (
            root
            / "3_Analysis_and_Linking/reviewed_evidence/records/arc_frameworks.json"
        )
        bindings = root / "4_Database/reconstruction/decisions/arc_frameworks.json"
        evidence.parent.mkdir(parents=True)
        bindings.parent.mkdir(parents=True)
        evidence.write_text(json.dumps([dict(evidence_id=key, **body)]))
        bindings.write_text(
            json.dumps([dict(legacy_mof_id=1, framework_id=2, evidence_id=key)])
        )
        return evidence, bindings, body

    def test_reconstructs_original_row_and_rejects_changed_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            evidence, _, body = self.fixture(root)
            self.assertEqual(
                load_arc_corrections(root),
                [dict(legacy_mof_id=1, framework_id=2, **body)],
            )
            rows = json.loads(evidence.read_text())
            rows[0]["evidence"]["name"] = "different_structure"
            evidence.write_text(json.dumps(rows))
            with self.assertRaisesRegex(ValueError, "Changed"):
                load_arc_corrections(root)

    def test_missing_evidence_binding_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, bindings, _ = self.fixture(root)
            rows = json.loads(bindings.read_text())
            rows[0]["evidence_id"] = "unknown"
            bindings.write_text(json.dumps(rows))
            with self.assertRaisesRegex(ValueError, "missing evidence"):
                load_arc_corrections(root)
